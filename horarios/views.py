from __future__ import annotations

from datetime import date, datetime

from django.db import transaction
from django.utils.timezone import now
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from academico import models
from horarios.services import ConflictEngine, RoomFinder, SessionGenerator

from .models import ScheduleException, TeacherAvailability, TimeBlock, WeeklySlot
from .serializers import (
    ScheduleExceptionSerializer,
    TeacherAvailabilitySerializer,
    TimeBlockSerializer,
    WeeklySlotBulkItemSerializer,
    WeeklySlotBulkResultSerializer,
    WeeklySlotReadSerializer,
    WeeklySlotWriteSerializer,
)


# =========================================================
# Permisos
# =========================================================
def user_is_teacher_of_course_subject(user, course_subject_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    from academico.models import TeacherAssignment
    today = now().date()
    return TeacherAssignment.objects.filter(
        teacher=user,
        course_subject_id=course_subject_id,
        start_date__lte=today
    ).filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=today)).exists()


class IsReaderAnyoneWriterAdminOrTeacher(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.is_staff:
            return True
        if isinstance(obj, WeeklySlot):
            return user_is_teacher_of_course_subject(request.user, obj.course_subject_id)
        return False


# =========================================================
# BaseViewSet
# =========================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, type] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(v: str | None):
        return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"} if v is not None else None


# =========================================================
# TimeBlocks
# =========================================================
class TimeBlockViewSet(SmartModelViewSet):
    queryset = TimeBlock.objects.select_related("period").all()
    serializer_class = TimeBlockSerializer
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    search_fields = ("code", "label", "period__name")
    ordering_fields = ("period__start_date", "start_time", "code")
    ordering = ("period__start_date", "start_time")

    def get_queryset(self):
        qs = super().get_queryset()
        period = self.request.query_params.get("period")
        if period:
            qs = qs.filter(period_id=period) if str(period).isdigit() else qs.filter(period__name=period)
        return qs


# =========================================================
# Weekly Slots
# =========================================================
class WeeklySlotViewSet(SmartModelViewSet):
    queryset = (WeeklySlot.objects
                .select_related("period", "course_subject",
                                "course_subject__course", "course_subject__subject",
                                "time_block", "room", "teacher_override")
                .all())
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = WeeklySlotReadSerializer
    serializer_action_classes = {
        "create": WeeklySlotWriteSerializer,
        "update": WeeklySlotWriteSerializer,
        "partial_update": WeeklySlotWriteSerializer,
        "bulk_upsert": WeeklySlotBulkItemSerializer,
    }

    def perform_create(self, serializer):
        obj = serializer.save()
        if not (user_is_teacher_of_course_subject(self.request.user, obj.course_subject_id) or self.request.user.is_staff):
            raise PermissionDenied("No tiene permiso para crear slots en este Curso–Asignatura.")

    @action(detail=False, methods=["get"], url_path="validate-conflicts")
    def validate_conflicts(self, request):
        qs = self.get_queryset().filter(is_active=True)
        conflicts = ConflictEngine.find_weekly_conflicts(qs=qs)
        return Response(conflicts)

    @action(detail=False, methods=["get"], url_path="suggest-room")
    def suggest_room(self, request):
        period = request.query_params.get("period")
        day = int(request.query_params.get("day", -1))
        tb = request.query_params.get("time_block")
        start = request.query_params.get("start_time")
        end = request.query_params.get("end_time")

        if tb:
            block = TimeBlock.objects.get(id=tb)
            st, en = block.start_time, block.end_time
            period_id = block.period_id
        elif all([period, start, end]):
            st = datetime.strptime(start, "%H:%M").time()
            en = datetime.strptime(end, "%H:%M").time()
            period_id = int(period)
        else:
            raise ValidationError("Debe indicar 'time_block' o ('period', 'start_time', 'end_time').")

        rooms = RoomFinder.free_rooms(period_id=period_id, day_of_week=day, start=st, end=en)
        return Response({"free_rooms": rooms})

    @action(detail=False, methods=["post"], url_path="generate-sessions")
    def generate_sessions(self, request):
        try:
            start_date = date.fromisoformat(request.data["start_date"])
            end_date = date.fromisoformat(request.data["end_date"])
        except Exception:
            raise ValidationError("Fechas inválidas. Use formato YYYY-MM-DD.")

        qs = self.get_queryset().filter(is_active=True)
        result = SessionGenerator.generate(qs, start_date=start_date, end_date=end_date)
        return Response({
            "created_session_ids": result.created_session_ids,
            "skipped": result.skipped
        })

    @action(detail=False, methods=["post"], url_path="bulk-upsert")
    def bulk_upsert(self, request):
        if not isinstance(request.data, list):
            raise ValidationError("Debe enviar una lista de slots.")
        ok_ids, errors = [], []
        with transaction.atomic():
            for idx, payload in enumerate(request.data):
                ser = WeeklySlotBulkItemSerializer(data=payload)
                if not ser.is_valid():
                    errors.append({"index": idx, "errors": ser.errors})
                    continue
                vd = ser.validated_data
                obj, _ = WeeklySlot.objects.update_or_create(
                    period=vd["period"],
                    course_subject=vd["course_subject"],
                    day_of_week=vd["day_of_week"],
                    defaults={
                        "time_block": vd.get("time_block"),
                        "start_time": vd.get("start_time"),
                        "end_time": vd.get("end_time"),
                        "room": vd.get("room"),
                        "teacher_override": vd.get("teacher_override"),
                        "is_active": vd.get("is_active", True),
                        "notes": vd.get("notes", ""),
                    },
                )
                ok_ids.append(obj.id)

        return Response(WeeklySlotBulkResultSerializer({"ok_ids": ok_ids, "errors": errors}).data)


# =========================================================
# Excepciones y disponibilidad
# =========================================================
class ScheduleExceptionViewSet(SmartModelViewSet):
    queryset = ScheduleException.objects.select_related("weekly_slot").all()
    serializer_class = ScheduleExceptionSerializer
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]


class TeacherAvailabilityViewSet(SmartModelViewSet):
    queryset = TeacherAvailability.objects.select_related("teacher", "period").all()
    serializer_class = TeacherAvailabilitySerializer
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
