# observaciones/serializers.py
from __future__ import annotations

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .choices import (
    ActionType,
    Compliance,
    ConsentStatus,
    FollowUpStatus,
    VisibilityScope,
)
from .models import (
    Action,
    FollowUp,
    Observation,
    ObservationAttachment,
    ObservationTag,
    Referral,
    ShareLog,
)
from .services.followups import (
    create_action,
    create_followup,
    mark_action_compliance,
    set_followup_status,
)
from .services.logic import (
    add_tags,
    close_observation,
    create_observation,
    remove_tags,
    share_with_guardians,
    update_observation,
)
from .validators import (
    validate_action_compliance_change,
    validate_attachments,
    validate_followup_transition,
    validate_share_to_guardians,
)

User = get_user_model()

# Permite configurar el nombre real de los modelos si difieren
ACADEMICO_STUDENT_MODEL = getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")
ACADEMICO_COURSE_MODEL  = getattr(settings, "ACADEMICO_COURSE_MODEL",  "academico.Course")


def _split_model_label(label: str) -> tuple[str, str]:
    """Convierte 'app.Model' -> ('app', 'Model')."""
    try:
        app_label, model_name = label.split(".", 1)
        return app_label, model_name
    except ValueError:
        return label, ""


# -----------------------
# Read-only helpers
# -----------------------
class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = ObservationTag
        fields = ["id", "name", "slug", "active"]


class AttachmentReadSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = ObservationAttachment
        fields = ["id", "title", "file", "content_type", "size", "uploaded_by", "uploaded_by_username", "created_at"]


class FollowUpReadSerializer(serializers.ModelSerializer):
    responsible_username = serializers.CharField(source="responsible.username", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = FollowUp
        fields = [
            "id", "title", "notes", "due_at", "status", "status_label",
            "responsible", "responsible_username", "completed_at",
            "created_at", "updated_at"
        ]


class ActionReadSerializer(serializers.ModelSerializer):
    responsible_username = serializers.CharField(source="responsible.username", read_only=True)
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    compliance_label = serializers.CharField(source="get_compliance_display", read_only=True)

    class Meta:
        model = Action
        fields = [
            "id", "type", "type_label", "description", "responsible", "responsible_username",
            "due_at", "compliance", "compliance_label", "fulfilled_at", "created_at", "updated_at"
        ]


class ReferralReadSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = Referral
        fields = ["id", "type", "type_label", "notes", "target_ct", "target_id", "created_at"]


class ShareLogReadSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = ShareLog
        fields = ["id", "actor", "actor_username", "audience", "reason", "notes", "shared_at"]


# -----------------------
# Observation
# -----------------------
class ObservationReadSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    coauthor_username = serializers.CharField(source="coauthor.username", read_only=True)
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    visibility_scope_label = serializers.CharField(source="get_visibility_scope_display", read_only=True)
    consent_status_label = serializers.CharField(source="get_consent_status_display", read_only=True)

    # labels útiles
    student_label = serializers.SerializerMethodField()
    author_label = serializers.SerializerMethodField()
    coauthor_label = serializers.SerializerMethodField()

    tags = TagSerializer(many=True, read_only=True)
    attachments = AttachmentReadSerializer(many=True, read_only=True)
    followups = FollowUpReadSerializer(many=True, read_only=True)
    actions = ActionReadSerializer(many=True, read_only=True)
    referrals = ReferralReadSerializer(many=True, read_only=True)
    share_logs = ShareLogReadSerializer(many=True, read_only=True)

    class Meta:
        model = Observation
        fields = [
            "id", "student", "student_label", "course",
            "author", "author_username", "author_label",
            "coauthor", "coauthor_username", "coauthor_label",
            "type", "type_label", "status", "status_label", "severity", "severity_label",
            "title", "summary", "occurred_at",
            "sensitive", "visibility_scope", "visibility_scope_label",
            "consent_status", "consent_status_label", "consent_record",
            "details", "tags", "attachments", "followups", "actions", "referrals", "share_logs",
            "shared_with_guardians", "last_shared_at",
            "referred_to",
            "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_student_label(self, obj):
        return str(obj.student)

    def get_author_label(self, obj):
        return getattr(obj.author, "get_full_name", lambda: "")() or getattr(obj.author, "username", None)

    def get_coauthor_label(self, obj):
        return getattr(obj.coauthor, "get_full_name", lambda: "")() or (obj.coauthor.username if obj.coauthor_id else None)


class ObservationWriteSerializer(serializers.Serializer):
    """
    Resolver Student/Course en __init__ para evitar LookupError si los modelos
    aún no están cargados cuando se importa este módulo.
    """
    # placeholders; se reasignan en __init__
    student = serializers.PrimaryKeyRelatedField(queryset=Observation.objects.none())
    course = serializers.PrimaryKeyRelatedField(queryset=Observation.objects.none(), required=False, allow_null=True)

    type = serializers.ChoiceField(choices=Observation._meta.get_field("type").choices)
    severity = serializers.ChoiceField(choices=Observation._meta.get_field("severity").choices)
    title = serializers.CharField(max_length=140)
    summary = serializers.CharField()
    occurred_at = serializers.DateTimeField(required=False)

    sensitive = serializers.BooleanField(default=False)
    visibility_scope = serializers.ChoiceField(
        choices=Observation._meta.get_field("visibility_scope").choices,
        default=VisibilityScope.EQUIPO_CURSO,
    )

    consent_status = serializers.ChoiceField(
        choices=Observation._meta.get_field("consent_status").choices,
        default=ConsentStatus.NO_APLICA,
    )
    consent_record = serializers.CharField(required=False, allow_blank=True)

    details = serializers.JSONField(required=False)
    tag_slugs = serializers.ListField(child=serializers.CharField(), required=False)
    files = serializers.ListField(child=serializers.FileField(), required=False)

    coauthor = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    referred_to = serializers.CharField(required=False, allow_blank=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Resolver modelos en tiempo de ejecución
        s_app, s_model = _split_model_label(ACADEMICO_STUDENT_MODEL)
        c_app, c_model = _split_model_label(ACADEMICO_COURSE_MODEL)

        try:
            StudentModel = apps.get_model(s_app, s_model)
        except Exception:
            StudentModel = None

        try:
            CourseModel = apps.get_model(c_app, c_model)
        except Exception:
            CourseModel = None

        # Asignar querysets reales si se pudieron resolver
        if StudentModel is not None:
            self.fields["student"].queryset = StudentModel.objects.all()
        if CourseModel is not None:
            self.fields["course"].queryset = CourseModel.objects.all()

    def validate(self, attrs):
        files = attrs.get("files") or []
        validate_attachments(files)
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        author = request.user
        files = validated_data.pop("files", [])
        tag_slugs = validated_data.pop("tag_slugs", [])
        coauthor = validated_data.pop("coauthor", None)

        obs = create_observation(
            author=author,
            tag_slugs=tag_slugs,
            files=files,
            **validated_data,
        )
        if coauthor:
            obs.coauthor = coauthor
            obs.save(update_fields=["coauthor", "updated_at"])
        return obs

    def update(self, instance: Observation, validated_data):
        files = validated_data.pop("files", [])
        tag_slugs = validated_data.pop("tag_slugs", None)
        return update_observation(
            observation=instance,
            actor=self.context["request"].user,
            files=files,
            tag_slugs=tag_slugs,
            **validated_data,
        )


# -----------------------
# Comandos específicos (acciones)
# -----------------------
class CloseObservationSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        close_observation(observation=obs, actor=self.context["request"].user)
        return {"ok": True}


class ShareWithGuardiansSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        obs: Observation = self.context["observation"]
        validate_share_to_guardians(obs)
        return attrs

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        out = share_with_guardians(
            observation=obs,
            actor=self.context["request"].user,
            reason=self.validated_data.get("reason", ""),
            notes=self.validated_data.get("notes", ""),
        )
        return {"ok": True, "shared_at": out.last_shared_at}


class AddTagsSerializer(serializers.Serializer):
    tag_slugs = serializers.ListField(child=serializers.CharField())

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        add_tags(observation=obs, tag_slugs=self.validated_data["tag_slugs"])
        return {"ok": True}


class RemoveTagsSerializer(serializers.Serializer):
    tag_slugs = serializers.ListField(child=serializers.CharField())

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        remove_tags(observation=obs, tag_slugs=self.validated_data["tag_slugs"])
        return {"ok": True}


class UploadAttachmentsSerializer(serializers.Serializer):
    files = serializers.ListField(child=serializers.FileField())

    def validate(self, attrs):
        validate_attachments(attrs.get("files") or [])
        return attrs

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        files = self.validated_data["files"]
        update_observation(observation=obs, actor=self.context["request"].user, files=files)
        return {"ok": True}


# -----------------------
# FollowUp & Action (write)
# -----------------------
class FollowUpWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140)
    notes = serializers.CharField(required=False, allow_blank=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    responsible = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        f = create_followup(
            observation=obs,
            title=self.validated_data["title"],
            responsible=self.validated_data.get("responsible"),
            due_at=self.validated_data.get("due_at"),
            notes=self.validated_data.get("notes", ""),
        )
        return f


class FollowUpStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=FollowUpStatus.choices)

    def validate(self, attrs):
        f: FollowUp = self.context["followup"]
        validate_followup_transition(f, attrs["status"])
        return attrs

    def save(self, **kwargs):
        f: FollowUp = self.context["followup"]
        return set_followup_status(followup=f, new_status=self.validated_data["status"])


class ActionWriteSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=ActionType.choices)
    description = serializers.CharField(required=False, allow_blank=True)
    responsible = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        a = create_action(
            observation=obs,
            type=self.validated_data["type"],
            responsible=self.validated_data.get("responsible"),
            description=self.validated_data.get("description", ""),
            due_at=self.validated_data.get("due_at"),
        )
        return a


class ActionComplianceSerializer(serializers.Serializer):
    compliance = serializers.ChoiceField(choices=Compliance.choices)

    def validate(self, attrs):
        validate_action_compliance_change(attrs["compliance"])
        return attrs

    def save(self, **kwargs):
        a: Action = self.context["action"]
        return mark_action_compliance(action=a, compliance=self.validated_data["compliance"])
