from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .choices import (
    PlanStatus,
    SessionType,
)
from .models import (
    ClosureReport,
    GuardianCommunication,
    IntakeAssessment,
    PDADocument,
    PlanObjective,
    ProgressReview,
    Referral,
    Session,
    SessionAttendance,
    SupportPlan,
)
from .validators import (
    ensure_consent_if_required,
    ensure_single_active_plan,
    validate_plan_transition,
    validate_referral_transition,
    validate_session_payload,
)


# =========================
# Helpers
# =========================
def _display_user(u) -> str | None:
    if not u:
        return None
    return (getattr(u, "get_full_name", lambda: "")() or getattr(u, "username", None))

def _display_course(c) -> str | None:
    return str(c) if c else None

def _abs_url(request, f) -> str | None:
    try:
        if not f:
            return None
        return request.build_absolute_uri(f.url)
    except Exception:
        return None


# =========================
# Referral
# =========================
class ReferralReadSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    student_label = serializers.SerializerMethodField()
    referred_by_label = serializers.SerializerMethodField()
    co_referred_by_label = serializers.SerializerMethodField()
    reason_labels = serializers.SerializerMethodField()

    class Meta:
        model = Referral
        fields = [
            "id", "student", "student_label", "course",
            "referred_by", "referred_by_label", "co_referred_by", "co_referred_by_label",
            "status", "status_label", "priority", "priority_label",
            "reasons", "reason_labels", "other_reason",
            "description", "attachments_meta",
            "consent_status", "consent_at",
            "referred_at", "first_response_at",
            "created_at", "updated_at",
        ]

    def get_student_label(self, obj): return str(obj.student)
    def get_referred_by_label(self, obj): return _display_user(obj.referred_by)
    def get_co_referred_by_label(self, obj): return _display_user(obj.co_referred_by)
    def get_reason_labels(self, obj): return obj.reason_labels()


class ReferralWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Referral
        fields = [
            "id", "student", "course",
            "referred_by", "co_referred_by",
            "status", "priority",
            "reasons", "other_reason",
            "description", "attachments_meta",
            "consent_status", "referred_at",
        ]

    def validate(self, attrs):
        # transición (si es update)
        if self.instance and "status" in attrs:
            validate_referral_transition(self.instance.status, attrs["status"])
        return attrs


# =========================
# Intake
# =========================
class IntakeAssessmentSerializer(serializers.ModelSerializer):
    assessed_by_label = serializers.SerializerMethodField()
    consent_document_url = serializers.SerializerMethodField()

    class Meta:
        model = IntakeAssessment
        fields = [
            "id", "referral", "assessed_by", "assessed_by_label",
            "screening_date", "instruments", "findings", "agreements",
            "consent_status", "consent_document", "consent_document_url", "consent_guardian_name",
            "created_at", "updated_at",
        ]

    def get_assessed_by_label(self, obj): return _display_user(obj.assessed_by)
    def get_consultant_label(self, obj): return _display_user(obj.assessed_by)
    def get_consent_document_url(self, obj):
        return _abs_url(self.context.get("request"), obj.consent_document)


# =========================
# Plan (PIA) + Objetivos
# =========================
class PlanObjectiveReadSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    domain_label = serializers.CharField(source="get_domain_display", read_only=True)
    teacher_label = serializers.SerializerMethodField()

    class Meta:
        model = PlanObjective
        fields = [
            "id", "plan", "domain", "domain_label", "title", "description",
            "subject", "teacher", "teacher_label",
            "baseline", "target", "metric_unit",
            "status", "status_label", "due_date",
            "progress_percent", "progress_notes",
            "created_at", "updated_at",
        ]

    def get_teacher_label(self, obj): return _display_user(obj.teacher)


class PlanObjectiveWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanObjective
        fields = [
            "id", "plan", "domain", "title", "description",
            "subject", "teacher", "baseline", "target", "metric_unit",
            "status", "due_date", "progress_percent", "progress_notes",
        ]


class SupportPlanReadSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    owner_label = serializers.SerializerMethodField()
    student = serializers.SerializerMethodField()
    objectives = PlanObjectiveReadSerializer(many=True, read_only=True)

    class Meta:
        model = SupportPlan
        fields = [
            "id", "referral", "student",
            "owner", "owner_label", "status", "status_label",
            "start_date", "end_date", "review_every_weeks",
            "accommodations", "strategies", "notes",
            "objectives",
            "created_at", "updated_at",
        ]

    def get_owner_label(self, obj): return _display_user(obj.owner)
    def get_student(self, obj): return str(obj.referral.student)


class SupportPlanWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportPlan
        fields = [
            "id", "referral", "owner", "status",
            "start_date", "end_date", "review_every_weeks",
            "accommodations", "strategies", "notes",
        ]

    def validate(self, attrs):
        referral = attrs.get("referral", getattr(self.instance, "referral", None))
        new_status = attrs.get("status", getattr(self.instance, "status", PlanStatus.DRAFT))
        # reglas clave
        if new_status in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD):
            ensure_consent_if_required(referral, target_status=new_status)
            ensure_single_active_plan(referral, ignore_plan_id=getattr(self.instance, "id", None))
        if self.instance:
            validate_plan_transition(self.instance.status, new_status)
        return attrs


# =========================
# Sesiones + asistencia
# =========================
class SessionAttendanceSerializer(serializers.ModelSerializer):
    mark_label = serializers.CharField(source="get_mark_display", read_only=True)
    student_label = serializers.SerializerMethodField()
    recorded_by_label = serializers.SerializerMethodField()

    class Meta:
        model = SessionAttendance
        fields = ["id", "session", "student", "student_label", "mark", "mark_label", "notes", "recorded_by", "recorded_by_label", "created_at"]

    def get_student_label(self, obj): return str(obj.student)
    def get_recorded_by_label(self, obj): return _display_user(obj.recorded_by)


class SessionReadSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    professional_label = serializers.SerializerMethodField()
    co_professional_label = serializers.SerializerMethodField()
    room_label = serializers.SerializerMethodField()
    referral_student = serializers.SerializerMethodField()
    duration_minutes = serializers.SerializerMethodField()
    objectives = PlanObjectiveReadSerializer(many=True, read_only=True)
    attendances = SessionAttendanceSerializer(many=True, read_only=True)

    class Meta:
        model = Session
        fields = [
            "id", "referral", "plan",
            "type", "type_label", "status", "status_label",
            "start", "end", "room", "room_label",
            "professional", "professional_label", "co_professional", "co_professional_label",
            "notes", "materials", "homework",
            "objectives", "attendances",
            "referral_student", "duration_minutes",
            "created_at", "updated_at",
        ]

    def get_professional_label(self, obj): return _display_user(obj.professional)
    def get_co_professional_label(self, obj): return _display_user(obj.co_professional)
    def get_room_label(self, obj): return obj.room.short_label() if obj.room_id else None
    def get_referral_student(self, obj): return str(obj.referral.student)
    def get_duration_minutes(self, obj): return obj.duration_minutes


class SessionWriteSerializer(serializers.ModelSerializer):
    objective_ids = serializers.ListField(child=serializers.IntegerField(), write_only=True, required=False)
    expected_attendees = serializers.IntegerField(write_only=True, required=False, min_value=1)

    class Meta:
        model = Session
        fields = [
            "id", "referral", "plan",
            "type", "status",
            "start", "end", "room",
            "professional", "co_professional",
            "notes", "materials", "homework",
            "objective_ids", "expected_attendees",
        ]

    def validate(self, attrs):
        data = {**attrs}
        instance = self.instance
        # payload para validador integral
        referral = data.get("referral", getattr(instance, "referral", None))
        plan = data.get("plan", getattr(instance, "plan", None))
        prof = data.get("professional", getattr(instance, "professional", None))
        room = data.get("room", getattr(instance, "room", None))
        start = data.get("start", getattr(instance, "start", None))
        end = data.get("end", getattr(instance, "end", None))
        session_type = data.get("type", getattr(instance, "type", SessionType.INDIVIDUAL))
        expected = self.initial_data.get("expected_attendees")

        validate_session_payload(
            referral=referral, plan=plan, professional=prof, room=room,
            start=start, end=end, session_type=session_type,
            expected_attendees_count=expected,
            ignore_session_id=getattr(instance, "id", None),
        )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Session:
        ids = validated_data.pop("objective_ids", None)
        obj = super().create(validated_data)
        if ids:
            from .models import PlanObjective
            obj.objectives.set(PlanObjective.objects.filter(id__in=set(ids)))
        return obj

    def update(self, instance: Session, validated_data: dict[str, Any]) -> Session:
        ids = validated_data.pop("objective_ids", None)
        obj = super().update(instance, validated_data)
        if ids is not None:
            from .models import PlanObjective
            obj.objectives.set(PlanObjective.objects.filter(id__in=set(ids)))
        return obj


# =========================
# Comunicaciones, Revisiones, Cierre
# =========================
class GuardianCommunicationSerializer(serializers.ModelSerializer):
    audience_label = serializers.CharField(source="get_audience_display", read_only=True)
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    by_label = serializers.SerializerMethodField()

    class Meta:
        model = GuardianCommunication
        fields = [
            "id", "referral", "plan",
            "audience", "audience_label", "channel", "channel_label",
            "subject", "summary", "communication_at",
            "by", "by_label",
            "created_at", "updated_at",
        ]

    def get_by_label(self, obj): return _display_user(obj.by)


class ProgressReviewSerializer(serializers.ModelSerializer):
    outcome_label = serializers.CharField(source="get_outcome_display", read_only=True)

    class Meta:
        model = ProgressReview
        fields = [
            "id", "plan", "reviewed_at",
            "outcome", "outcome_label", "summary", "recommendations",
            "next_review_at", "created_at", "updated_at",
        ]


class ClosureReportSerializer(serializers.ModelSerializer):
    exit_type_label = serializers.CharField(source="get_exit_type_display", read_only=True)
    risk_level_label = serializers.CharField(source="get_risk_level_display", read_only=True)

    class Meta:
        model = ClosureReport
        fields = [
            "id", "plan", "exit_type", "exit_type_label",
            "exit_date", "risk_level", "risk_level_label",
            "results_summary", "recommendations",
            "delivered_to_guardian", "delivered_at",
            "created_at", "updated_at",
        ]


# =========================
# Documentos
# =========================
class PDADocumentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    content_object_str = serializers.SerializerMethodField()

    class Meta:
        model = PDADocument
        fields = ["id", "content_type", "object_id", "content_object_str", "file", "url", "title", "notes", "uploaded_by", "created_at"]

    def get_url(self, obj): return _abs_url(self.context.get("request"), obj.file)
    def get_content_object_str(self, obj):
        try:
            return str(obj.content_object)
        except Exception:
            return f"{obj.content_type_id}:{obj.object_id}"
