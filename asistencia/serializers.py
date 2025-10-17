
# apps/asistencia/serializers.py
from __future__ import annotations

from typing import Any

from rest_framework import serializers

from asistencia.models_summary import AttendanceSummary

from .models import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationCategory,
    JustificationStatus,
)


# ---------------------------
# Helpers
# ---------------------------
def _bool(v: Any) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


def period_id(obj) -> int:
    return getattr(obj, "id", obj)


# =========================================================
# Sesión de asistencia
# =========================================================
class AttendanceSessionReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)
    taken_by_username = serializers.CharField(source="taken_by.username", read_only=True)
    ref = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceSession
        fields = [
            "id", "period", "period_label", "course_subject", "course_label", "subject_name",
            "date", "block_code", "start_time", "end_time", "planned_students",
            "taken_by", "taken_by_username",
            "is_closed", "closed_at", "notes",
            "ref", "created_at", "updated_at"
        ]

    def get_ref(self, obj):
        return obj.block_code or (f"{obj.start_time}-{obj.end_time}" if obj.start_time and obj.end_time else "")


class AttendanceSessionWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceSession
        fields = [
            "id", "period", "course_subject", "date",
            "block_code", "start_time", "end_time",
            "planned_students", "taken_by", "notes", "is_closed"
        ]
        read_only_fields = ("is_closed",)

    def validate(self, attrs):
        period = attrs.get("period", getattr(self.instance, "period", None))
        cs = attrs.get("course_subject", getattr(self.instance, "course_subject", None))
        block_code = (attrs.get("block_code", getattr(self.instance, "block_code", "")) or "").strip()
        st = attrs.get("start_time", getattr(self.instance, "start_time", None))
        en = attrs.get("end_time", getattr(self.instance, "end_time", None))

        if not block_code and (st is None or en is None):
            raise serializers.ValidationError("Indique 'block_code' o un rango horario 'start_time'/'end_time'.")

        if st and en and en < st:
            raise serializers.ValidationError("La hora de fin no puede ser anterior a la de inicio.")

        if period and cs and period_id(period) != cs.course.period_id:
            raise serializers.ValidationError("El período no coincide con el del Curso–Asignatura.")

        return attrs


# =========================================================
# Justificación de asistencia
# =========================================================
class AttendanceJustificationReadSerializer(serializers.ModelSerializer):
    student_display = serializers.SerializerMethodField()
    session_ref = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()
    decided_by_username = serializers.CharField(source="decided_by.username", read_only=True)
    submitted_by_username = serializers.CharField(source="submitted_by.username", read_only=True)

    class Meta:
        model = AttendanceJustification
        fields = [
            "id", "student", "student_display", "session", "session_ref", "date",
            "category", "category_label", "reason", "evidence",
            "status", "status_label", "decided_by", "decided_by_username",
            "decided_at", "decision_notes", "submitted_by", "submitted_by_username",
            "created_at", "updated_at"
        ]

    def get_student_display(self, obj):
        try:
            return str(obj.student)
        except Exception:
            return obj.student_id

    def get_session_ref(self, obj):
        if not obj.session_id:
            return None
        s = obj.session
        return (s.block_code or f"{s.start_time}-{s.end_time}") + f" · {s.date}"

    def get_status_label(self, obj):
        return JustificationStatus(obj.status).label

    def get_category_label(self, obj):
        return JustificationCategory(obj.category).label


class AttendanceJustificationWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceJustification
        fields = [
            "id", "student", "session", "date", "category", "reason", "evidence",
            "status", "decided_by", "decided_at", "decision_notes", "submitted_by"
        ]
        read_only_fields = ("decided_by", "decided_at")

    def create(self, validated_data):
        # Asigna automáticamente el usuario logueado si no se indica
        if not validated_data.get("submitted_by"):
            request = self.context.get("request")
            if request and request.user.is_authenticated:
                validated_data["submitted_by"] = request.user
        return super().create(validated_data)

    def validate(self, attrs):
        session = attrs.get("session", getattr(self.instance, "session", None))
        date = attrs.get("date", getattr(self.instance, "date", None))
        status = attrs.get("status", getattr(self.instance, "status", JustificationStatus.PENDIENTE))

        if session and date and session.date != date:
            raise serializers.ValidationError("La fecha debe coincidir con la fecha de la sesión seleccionada.")

        if status not in JustificationStatus.values:
            raise serializers.ValidationError("Estado de justificación inválido.")
        return attrs


# =========================================================
# Registro de asistencia (individual)
# =========================================================
class AttendanceRecordReadSerializer(serializers.ModelSerializer):
    student_display = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    justification_status = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = [
            "id", "session", "student", "student_display",
            "status", "status_label", "minutes_late", "justification", "justification_status",
            "notes", "created_at", "updated_at"
        ]

    def get_student_display(self, obj):
        try:
            return str(obj.student)
        except Exception:
            return obj.student_id

    def get_status_label(self, obj):
        return AttendanceStatus(obj.status).label

    def get_justification_status(self, obj):
        if obj.justification_id:
            try:
                return JustificationStatus(obj.justification.status).label
            except Exception:
                return obj.justification.status
        return None


class AttendanceRecordWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceRecord
        fields = ["id", "session", "student", "status", "minutes_late", "justification", "notes"]

    def validate(self, attrs):
        status = attrs.get("status", getattr(self.instance, "status", AttendanceStatus.PRESENTE))
        minutes = attrs.get("minutes_late", getattr(self.instance, "minutes_late", 0))
        justif = attrs.get("justification", getattr(self.instance, "justification", None))
        session = attrs.get("session", getattr(self.instance, "session", None))

        if status == AttendanceStatus.ATRASO and minutes == 0:
            raise serializers.ValidationError("Para 'ATRASO' indique 'minutes_late' > 0.")

        if status == AttendanceStatus.JUSTIFICADA and not justif:
            raise serializers.ValidationError("Para 'JUSTIFICADA' debe adjuntar 'justification' aprobada.")

        if justif and justif.session_id and session and justif.session_id != session.id:
            raise serializers.ValidationError("La justificación pertenece a otra sesión.")

        return attrs


# =========================================================
# Bulk serializers (para carga masiva de registros)
# =========================================================
class AttendanceRecordItemSerializer(serializers.Serializer):
    session = serializers.IntegerField()
    student = serializers.IntegerField()
    status = serializers.ChoiceField(choices=AttendanceStatus.choices, default=AttendanceStatus.PRESENTE)
    minutes_late = serializers.IntegerField(required=False, default=0, min_value=0, max_value=120)
    justification = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=240)


class AttendanceRecordBulkResultSerializer(serializers.Serializer):
    ok_ids = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    errors = serializers.ListField(child=serializers.DictField(), read_only=True)


# =========================================================
# Resumen de asistencia (AttendanceSummary)
# =========================================================
class AttendanceSummarySerializer(serializers.ModelSerializer):
    student_display = serializers.SerializerMethodField()
    course_label = serializers.CharField(source="course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)

    class Meta:
        model = AttendanceSummary
        fields = [
            "id", "student", "student_display",
            "course_subject", "course_label", "subject_name",
            "period", "period_label",
            "total", "presentes", "ausentes", "justificadas", "atrasos",
            "actualizado_en"
        ]

    def get_student_display(self, obj):
        return str(obj.student)


# =========================================================
# Export serializer (para CSV u otros reportes)
# =========================================================
class AttendanceRecordExportSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    course_label = serializers.CharField(source="session.course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="session.course_subject.subject.name", read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = [
            "id", "student_name", "course_label", "subject_name",
            "session", "status", "minutes_late", "notes", "created_at"
        ]
