from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from django.apps import apps
from django.conf import settings
from django.db import models, transaction

from .models import ScheduleExceptionType, TimeBlock, WeeklySlot
from .utils import dates_for_weekday, interval_from_slot, overlaps


# =========================================================
# Helpers internos
# =========================================================
def _get_room_model():
    room_model_label = getattr(settings, "ROOM_MODEL", "salas.Room")
    return apps.get_model(room_model_label)


def _to_time(value: str | time) -> time:
    if isinstance(value, time):
        return value
    return datetime.strptime(value, "%H:%M").time()


def _get_academic_event_models():
    """Obtiene modelos de calendario académico si existen."""
    try:
        AcademicCalendarEvent = apps.get_model("academico", "AcademicCalendarEvent")
        AcademicEventType = apps.get_model("academico", "AcademicEventType")
        return AcademicCalendarEvent, AcademicEventType
    except Exception:
        return None, None


def _is_holiday(period, d: date) -> bool:
    AcademicCalendarEvent, AcademicEventType = _get_academic_event_models()
    if not AcademicCalendarEvent or not AcademicEventType:
        return False
    return AcademicCalendarEvent.objects.filter(
        period=period, start__date=d,
        event_type=AcademicEventType.FERIADO
    ).exists()


# =========================================================
# Conflictos
# =========================================================
@dataclass
class ConflictItem:
    day: int
    a_id: int
    b_id: int
    meta: dict[str, str]


class ConflictEngine:
    """Detecta conflictos de horario (salas, docentes, curso)."""

    @staticmethod
    def _interval(slot: WeeklySlot) -> tuple[time, time]:
        return interval_from_slot(slot)

    @staticmethod
    def find_weekly_conflicts(
        qs: models.QuerySet | None = None,
        *, period_id: int | None = None, course_subject_id: int | None = None
    ) -> dict[str, list[dict]]:
        if qs is None:
            qs = WeeklySlot.objects.select_related("time_block", "room", "teacher_override").filter(is_active=True)
        if period_id:
            qs = qs.filter(period_id=period_id)
        if course_subject_id:
            qs = qs.filter(course_subject_id=course_subject_id)

        by_day: dict[int, list[WeeklySlot]] = {}
        for s in qs:
            by_day.setdefault(s.day_of_week, []).append(s)

        conflicts = {"room_conflicts": [], "teacher_conflicts": [], "course_conflicts": []}

        for day, slots in by_day.items():
            slots.sort(key=lambda x: ConflictEngine._interval(x)[0])

            for i, a in enumerate(slots):
                a_st, a_en = ConflictEngine._interval(a)
                for b in slots[i + 1:]:
                    b_st, b_en = ConflictEngine._interval(b)
                    if b_st >= a_en:
                        break
                    if overlaps(a_st, a_en, b_st, b_en):
                        # Sala
                        if a.room_id and b.room_id and a.room_id == b.room_id:
                            conflicts["room_conflicts"].append({
                                "day": day, "room": a.room_id, "slot_a": a.id, "slot_b": b.id
                            })
                        # Docente efectivo
                        if a.effective_teacher == b.effective_teacher and a.effective_teacher:
                            conflicts["teacher_conflicts"].append({
                                "day": day, "teacher": a.effective_teacher.id,
                                "slot_a": a.id, "slot_b": b.id
                            })
                        # Curso
                        if a.course_subject_id == b.course_subject_id:
                            conflicts["course_conflicts"].append({
                                "day": day, "course_subject": a.course_subject_id,
                                "slot_a": a.id, "slot_b": b.id
                            })
        return conflicts

    @staticmethod
    def export_summary(conflicts: dict[str, list[dict]]) -> str:
        """Devuelve resumen textual útil para logs o reportes."""
        return (
            f"Salas: {len(conflicts['room_conflicts'])} | "
            f"Docentes: {len(conflicts['teacher_conflicts'])} | "
            f"Cursos: {len(conflicts['course_conflicts'])}"
        )


# =========================================================
# Generador de sesiones (para app asistencia)
# =========================================================
@dataclass
class SessionGenResult:
    created_session_ids: list[int]
    skipped: list[dict]  # {date, slot, reason}


class SessionGenerator:
    """Genera sesiones de asistencia en base a los horarios activos."""

    @staticmethod
    def generate(
        qs: models.QuerySet,
        *, start_date: date, end_date: date,
        dry_run: bool = False,
        notes_prefix: str = "",
    ) -> SessionGenResult:
        try:
            AttendanceSession = apps.get_model("asistencia", "AttendanceSession")
        except Exception:
            raise RuntimeError("La app 'asistencia' no está disponible.")

        created_ids: list[int] = []
        skipped: list[dict] = []

        for ws in qs.select_related("time_block", "period", "course_subject"):
            cur_dates = dates_for_weekday(start_date, end_date, ws.day_of_week)
            for d in cur_dates:
                if _is_holiday(ws.period, d):
                    skipped.append({"date": str(d), "slot": ws.id, "reason": "FERIADO"})
                    continue

                exc = ws.exceptions.filter(date=d).first()
                if exc and exc.type == ScheduleExceptionType.CANCELACION:
                    skipped.append({"date": str(d), "slot": ws.id, "reason": "CANCELACION"})
                    continue

                st, en = interval_from_slot(ws)
                room_final = ws.room
                teacher_final = ws.effective_teacher
                block_code = ws.time_block.code if ws.time_block_id else None
                notes = (notes_prefix or "")

                if exc:
                    if exc.type == ScheduleExceptionType.REPROGRAMACION and exc.new_start_time and exc.new_end_time:
                        st, en = exc.new_start_time, exc.new_end_time
                        block_code = None
                        notes = f"{notes} Reprogramado ({st}-{en}).".strip()
                    elif exc.type == ScheduleExceptionType.CAMBIO_SALA and exc.new_room_id:
                        room_final = exc.new_room
                    elif exc.type == ScheduleExceptionType.CAMBIO_DOCENTE and exc.new_teacher_id:
                        teacher_final = exc.new_teacher

                defaults = {
                    "period": ws.period,
                    "planned_students": 0,
                    "notes": notes,
                    "teacher": teacher_final,
                    "room": room_final,
                }
                if block_code:
                    params = dict(course_subject=ws.course_subject, date=d, block_code=block_code)
                else:
                    params = dict(course_subject=ws.course_subject, date=d, start_time=st, end_time=en)

                if dry_run:
                    exists = AttendanceSession.objects.filter(**params).exists()
                    if not exists:
                        created_ids.append(-1)
                    continue

                obj, created = AttendanceSession.objects.get_or_create(**params, defaults=defaults)
                if created:
                    created_ids.append(obj.id)

        return SessionGenResult(created_session_ids=created_ids, skipped=skipped)


# =========================================================
# Clonación de horarios
# =========================================================
@dataclass
class CloneOptions:
    include_inactive: bool = False
    copy_room: bool = True
    copy_teacher_override: bool = True
    map_blocks_by_code: bool = True


class CloneService:
    """Permite clonar horarios entre asignaturas o períodos."""

    @staticmethod
    @transaction.atomic
    def clone_course_subject(
        source_cs_id: int,
        target_cs_id: int,
        *, options: CloneOptions = CloneOptions()
    ) -> dict[str, int]:
        from academico.models import CourseSubject

        src_qs = WeeklySlot.objects.select_related("time_block", "period").filter(course_subject_id=source_cs_id)
        if not options.include_inactive:
            src_qs = src_qs.filter(is_active=True)

        try:
            target_cs = CourseSubject.objects.select_related("course").get(id=target_cs_id)
        except CourseSubject.DoesNotExist:
            raise ValueError("CourseSubject destino no existe.")

        target_period = target_cs.course.period
        tb_map = {tb.code: tb for tb in TimeBlock.objects.filter(period=target_period)} if options.map_blocks_by_code else {}

        created, skipped = 0, 0
        for src in src_qs:
            filters = dict(period=target_period, course_subject=target_cs, day_of_week=src.day_of_week)
            defaults = dict(
                room=src.room if options.copy_room else None,
                teacher_override=src.teacher_override if options.copy_teacher_override else None,
                is_active=src.is_active,
                notes=src.notes,
            )

            if src.time_block_id:
                dest_tb = tb_map.get(src.time_block.code)
                if dest_tb:
                    filters["time_block"] = dest_tb
                else:
                    filters.update(time_block=None, start_time=src.time_block.start_time, end_time=src.time_block.end_time)
            else:
                filters.update(time_block=None, start_time=src.start_time, end_time=src.end_time)

            obj, created_flag = WeeklySlot.objects.get_or_create(**filters, defaults=defaults)
            created += int(created_flag)
            skipped += int(not created_flag)

        return {"created": created, "skipped": skipped}


# =========================================================
# Buscador de salas
# =========================================================
class RoomFinder:
    """Devuelve salas disponibles en un horario dado."""

    @staticmethod
    def free_rooms(
        *, period_id: int, day_of_week: int,
        start: time, end: time, limit: int = 10
    ) -> list[dict]:
        Room = _get_room_model()
        occupied = set()
        qs = WeeklySlot.objects.filter(period_id=period_id, day_of_week=day_of_week, is_active=True, room__isnull=False)
        for ws in qs.select_related("time_block"):
            wst, wen = interval_from_slot(ws)
            if overlaps(start, end, wst, wen) and ws.room_id:
                occupied.add(ws.room_id)
        free_qs = Room.objects.exclude(id__in=list(occupied)).filter(active=True)
        return [{"id": r.id, "name": str(r)} for r in free_qs[:limit]]
