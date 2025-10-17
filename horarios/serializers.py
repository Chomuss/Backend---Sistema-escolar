# apps/horarios/serializers.py
from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .models import (
    ScheduleException,
    ScheduleLog,
    TeacherAvailability,
    TimeBlock,
    WeekDay,
    WeeklySlot,
)


# ======================================================
# Helpers
# ======================================================
def _bool(v: Any) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


def parse_course_subject_nk(nk: str) -> dict[str, Any]:
    """
    Permite recibir un identificador legible del tipo 'PERIODO|GRADO|SECCION|CODIGO_ASIGNATURA'
    y resolverlo a los objetos reales del modelo académico.
    """
    try:
        periodo_key, grade_str, section, subject_code = nk.split("|")
        grade = int(grade_str)
    except Exception:
        raise serializers.ValidationError(
            "Formato inválido de course_subject_nk. Use 'PERIODO|GRADO|SECCION|SUBJECT_CODE', ej.: '2025|10|B|MAT1'."
        )

    from academico.models import AcademicPeriod, Course, CourseSubject, Subject

    period_obj = None
    if str(periodo_key).isdigit():
        period_obj = AcademicPeriod.objects.filter(id=int(periodo_key)).first()
    if not period_obj:
        period_obj = AcademicPeriod.objects.filter(name=periodo_key).first()
    if not period_obj:
        raise serializers.ValidationError("Periodo no encontrado (use ID o name).")

    subj = Subject.objects.filter(code=subject_code).first()
    if not subj:
        raise serializers.ValidationError("Asignatura no encontrada para SUBJECT_CODE.")

    course = Course.objects.filter(period=period_obj, grade=grade, section=section.upper()).first()
    if not course:
        raise serializers.ValidationError("Curso no encontrado para PERIODO/GRADO/SECCION.")

    cs = CourseSubject.objects.filter(course=course, subject=subj).first()
    if not cs:
        raise serializers.ValidationError("CourseSubject no encontrado para el curso/asignatura indicados.")

    return {"course_subject": cs, "period": period_obj}


# ======================================================
# Bloques de tiempo
# ======================================================
class TimeBlockSerializer(serializers.ModelSerializer):
    period_label = serializers.CharField(source="period.name", read_only=True)

    class Meta:
        model = TimeBlock
        fields = [
            "id", "period", "period_label", "code", "start_time", "end_time", "label",
            "created_at", "updated_at"
        ]

    def validate(self, attrs):
        st = attrs.get("start_time", getattr(self.instance, "start_time", None))
        en = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if st and en and en <= st:
            raise serializers.ValidationError("La hora de fin debe ser posterior a la de inicio.")
        return attrs


# ======================================================
# WeeklySlot: lectura y escritura
# ======================================================
class WeeklySlotReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    subject_code = serializers.CharField(source="course_subject.subject.code", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)
    day_label = serializers.SerializerMethodField()
    room_label = serializers.SerializerMethodField()
    teacher_username = serializers.CharField(source="teacher_override.username", read_only=True)
    teacher_effective = serializers.CharField(source="effective_teacher.username", read_only=True)
    ref = serializers.SerializerMethodField()

    class Meta:
        model = WeeklySlot
        fields = [
            "id", "period", "period_label", "course_subject", "course_label",
            "subject_name", "subject_code",
            "day_of_week", "day_label",
            "time_block", "start_time", "end_time",
            "room", "room_label",
            "teacher_override", "teacher_username", "teacher_effective",
            "is_active", "notes",
            "ref", "created_at", "updated_at"
        ]

    def get_day_label(self, obj):
        try:
            return WeekDay(obj.day_of_week).label
        except Exception:
            return obj.day_of_week

    def get_room_label(self, obj):
        return str(obj.room) if obj.room_id else None

    def get_ref(self, obj):
        label = WeekDay(obj.day_of_week).label
        if obj.time_block_id:
            return f"{label} {obj.time_block.code}"
        if obj.start_time and obj.end_time:
            return f"{label} {obj.start_time}-{obj.end_time}"
        return label


class WeeklySlotWriteSerializer(serializers.ModelSerializer):
    course_subject_nk = serializers.CharField(required=False, write_only=True)
    period_name = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = WeeklySlot
        fields = [
            "id",
            "period", "period_name",
            "course_subject", "course_subject_nk",
            "day_of_week",
            "time_block", "start_time", "end_time",
            "room", "teacher_override",
            "is_active", "notes"
        ]

    def validate(self, attrs):
        nk = attrs.pop("course_subject_nk", None)
        p_name = attrs.pop("period_name", None)

        cs = attrs.get("course_subject", getattr(self.instance, "course_subject", None))
        period = attrs.get("period", getattr(self.instance, "period", None))

        if nk:
            resolved = parse_course_subject_nk(nk)
            cs = resolved["course_subject"]
            period = resolved["period"]
            attrs["course_subject"] = cs
            attrs["period"] = period

        if p_name and not attrs.get("period"):
            from academico.models import AcademicPeriod
            p = AcademicPeriod.objects.filter(name=p_name).first()
            if not p:
                raise serializers.ValidationError("Periodo no encontrado por 'period_name'.")
            attrs["period"] = p
            period = p

        day = attrs.get("day_of_week", getattr(self.instance, "day_of_week", None))
        if day is None or not (0 <= int(day) <= 6):
            raise serializers.ValidationError("El día de semana debe estar entre 0 (Lunes) y 6 (Domingo).")

        tb = attrs.get("time_block", getattr(self.instance, "time_block", None))
        st = attrs.get("start_time", getattr(self.instance, "start_time", None))
        en = attrs.get("end_time", getattr(self.instance, "end_time", None))

        if tb and (st or en):
            raise serializers.ValidationError("Use bloque o rango horario, pero no ambos.")
        if not tb and not (st and en):
            raise serializers.ValidationError("Indique 'time_block' o bien 'start_time' y 'end_time'.")
        if st and en and en <= st:
            raise serializers.ValidationError("La hora de fin debe ser posterior a la de inicio.")

        if cs and period and period.id != cs.course.period_id:
            raise serializers.ValidationError("El período no coincide con el del Curso–Asignatura.")
        if tb and period and tb.period_id != period.id:
            raise serializers.ValidationError("El bloque pertenece a otro período.")

        return attrs


# ============== Bulk Operations ==============
class WeeklySlotBulkItemSerializer(serializers.Serializer):
    course_subject = serializers.IntegerField(required=False)
    course_subject_nk = serializers.CharField(required=False)
    period = serializers.IntegerField(required=False)
    period_name = serializers.CharField(required=False)
    day_of_week = serializers.IntegerField()
    time_block = serializers.IntegerField(required=False)
    start_time = serializers.TimeField(required=False)
    end_time = serializers.TimeField(required=False)
    room = serializers.IntegerField(required=False, allow_null=True)
    teacher_override = serializers.IntegerField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, default=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=240)

    def validate(self, attrs):
        ws = WeeklySlotWriteSerializer(data=attrs)
        ws.is_valid(raise_exception=True)
        return ws.validated_data


class WeeklySlotBulkResultSerializer(serializers.Serializer):
    ok_ids = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    errors = serializers.ListField(child=serializers.DictField(), read_only=True)


# ======================================================
# Excepciones de horario
# ======================================================
class ScheduleExceptionSerializer(serializers.ModelSerializer):
    weekly_slot_ref = serializers.SerializerMethodField()

    class Meta:
        model = ScheduleException
        fields = [
            "id", "weekly_slot", "weekly_slot_ref",
            "date", "type",
            "new_room", "new_teacher", "new_start_time", "new_end_time",
            "notes", "created_at", "updated_at"
        ]

    def get_weekly_slot_ref(self, obj):
        try:
            return f"{obj.weekly_slot} · {obj.date}"
        except Exception:
            return str(obj.weekly_slot_id)


# ======================================================
# Log de cambios
# ======================================================
class ScheduleLogSerializer(serializers.ModelSerializer):
    slot_ref = serializers.CharField(source="slot.__str__", read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = ScheduleLog
        fields = [
            "id", "slot", "slot_ref",
            "action", "user_username", "timestamp", "notes"
        ]


# ======================================================
# Disponibilidad docente
# ======================================================
class TeacherAvailabilitySerializer(serializers.ModelSerializer):
    teacher_username = serializers.CharField(source="teacher.username", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)
    day_label = serializers.SerializerMethodField()

    class Meta:
        model = TeacherAvailability
        fields = [
            "id", "teacher", "teacher_username",
            "period", "period_label",
            "day_of_week", "day_label",
            "start_time", "end_time",
            "notes", "created_at", "updated_at"
        ]

    def get_day_label(self, obj):
        try:
            return WeekDay(obj.day_of_week).label
        except Exception:
            return obj.day_of_week

    def validate(self, attrs):
        st = attrs.get("start_time", getattr(self.instance, "start_time", None))
        en = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if st and en and en <= st:
            raise serializers.ValidationError("La hora de fin debe ser posterior a la de inicio.")
        day = attrs.get("day_of_week", getattr(self.instance, "day_of_week", None))
        if day is None or not (0 <= int(day) <= 6):
            raise serializers.ValidationError("El día de semana debe estar entre 0 (Lunes) y 6 (Domingo).")
        return attrs
