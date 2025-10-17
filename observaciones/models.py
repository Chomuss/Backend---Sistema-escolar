from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .choices import (
    EDITABLE_STATUSES,
    SEVERITY_REQUIRES_STRICT_SCOPE,
    ActionType,
    Compliance,
    ConsentStatus,
    FollowUpStatus,
    ObservationStatus,
    ObservationType,
    ReferralType,
    Severity,
    VisibilityScope,
)

User = get_user_model()

# ======================================================
# Utilidades base
# ======================================================
def now_dt():
    return timezone.now()


def get_student_model_label() -> str:
    return getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")


def get_course_model_label() -> str:
    return getattr(settings, "ACADEMICO_COURSE_MODEL", "academico.Course")


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Catálogo de etiquetas
# ======================================================
class ObservationTag(TimeStampedModel):
    name = models.CharField("Nombre", max_length=64, unique=True)
    slug = models.SlugField("Slug", max_length=72, unique=True)
    active = models.BooleanField("Activa", default=True)

    class Meta:
        db_table = "obs_tag"
        verbose_name = "Etiqueta de observación"
        verbose_name_plural = "Etiquetas de observación"
        ordering = ("name",)
        indexes = [
            models.Index(fields=["active"], name="ix_obstag_active"),
        ]

    def __str__(self) -> str:
        return self.name


# ======================================================
# Observación principal
# ======================================================
class Observation(TimeStampedModel):
    student = models.ForeignKey(
        get_student_model_label(),
        on_delete=models.CASCADE,
        related_name="observations",
        verbose_name="Estudiante"
    )
    course = models.ForeignKey(
        get_course_model_label(),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="observations",
        verbose_name="Curso"
    )

    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observations_authored")
    coauthor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="observations_coauthored")

    type = models.CharField("Tipo", max_length=3, choices=ObservationType.choices, default=ObservationType.ACADEMICA)
    status = models.CharField("Estado", max_length=4, choices=ObservationStatus.choices, default=ObservationStatus.ABIERTA)
    severity = models.CharField("Severidad", max_length=3, choices=Severity.choices, default=Severity.BAJA)

    title = models.CharField("Título", max_length=140, help_text="Resumen breve de la observación.")
    summary = models.TextField("Descripción", help_text="Describe hechos de forma objetiva y respetuosa.")
    occurred_at = models.DateTimeField("Ocurrió en", default=now_dt)

    sensitive = models.BooleanField("Contiene datos sensibles", default=False)
    visibility_scope = models.CharField("Visibilidad", max_length=3, choices=VisibilityScope.choices, default=VisibilityScope.EQUIPO_CURSO)

    consent_status = models.CharField("Consentimiento apoderados", max_length=3, choices=ConsentStatus.choices, default=ConsentStatus.NO_APLICA)
    consent_record = models.TextField("Registro de consentimiento", blank=True, default="", help_text="Cómo/cuándo se obtuvo el consentimiento (si aplica).")

    details = models.JSONField("Detalles estructurados", blank=True, default=dict)
    tags = models.ManyToManyField(ObservationTag, blank=True, related_name="observations")

    shared_with_guardians = models.BooleanField("Compartida con apoderados", default=False)
    last_shared_at = models.DateTimeField("Última compartición", null=True, blank=True)

    referred_to = models.CharField("Derivación breve (texto)", max_length=120, blank=True, default="")

    class Meta:
        db_table = "obs_observation"
        verbose_name = "Observación"
        verbose_name_plural = "Observaciones"
        ordering = ("-occurred_at", "-id")
        indexes = [
            models.Index(fields=["student", "-occurred_at"], name="ix_obs_student_time"),
            models.Index(fields=["status", "severity"], name="ix_obs_status_sev"),
            models.Index(fields=["sensitive", "visibility_scope"], name="ix_obs_sensitive_scope"),
            models.Index(fields=["created_at"], name="ix_obs_created"),
        ]

    def __str__(self) -> str:
        return f"OBS#{self.id} {self.get_type_display()} - {self.title}"

    def clean(self):
        if self.severity in SEVERITY_REQUIRES_STRICT_SCOPE and self.visibility_scope == VisibilityScope.EQUIPO_CURSO and not self.sensitive:
            pass

        if self.sensitive and self.shared_with_guardians and self.consent_status != ConsentStatus.CONCEDIDO:
            raise ValidationError("No se puede compartir información sensible con apoderados sin consentimiento concedido.")

        if self.shared_with_guardians and self.consent_status == ConsentStatus.NO_APLICA:
            raise ValidationError("Debe registrar consentimiento (o dejar Pendiente/Revocado) antes de compartir con apoderados.")

        if not self.title.strip() or not self.summary.strip():
            raise ValidationError("Título y descripción son obligatorios.")

    def can_edit(self) -> bool:
        return self.status in EDITABLE_STATUSES

    def close(self):
        self.status = ObservationStatus.CERRADA
        self.save(update_fields=["status", "updated_at"])


# ======================================================
# Adjuntos (archivos)
# ======================================================
def observation_upload_to(instance: ObservationAttachment, filename: str) -> str:
    ts = timezone.localtime()
    return f"observaciones/{instance.observation_id}/{ts:%Y/%m}/{filename}"


class ObservationAttachment(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField("Título", max_length=140, blank=True, default="")
    file = models.FileField("Archivo", upload_to=observation_upload_to)
    content_type = models.CharField("MIME", max_length=80, blank=True, default="")
    size = models.PositiveIntegerField("Tamaño (bytes)", default=0)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_uploads")

    class Meta:
        db_table = "obs_attachment"
        verbose_name = "Adjunto de observación"
        verbose_name_plural = "Adjuntos de observación"
        indexes = [
            models.Index(fields=["observation"], name="ix_obsatt_obs"),
            models.Index(fields=["created_at"], name="ix_obsatt_created"),
        ]

    def __str__(self) -> str:
        return f"ATT#{self.id} obs={self.observation_id} {self.title or self.file.name}"


# ======================================================
# Seguimientos y acciones
# ======================================================
class FollowUp(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="followups")
    title = models.CharField("Título", max_length=140)
    notes = models.TextField("Notas", blank=True, default="")
    due_at = models.DateTimeField("Fecha objetivo", null=True, blank=True)
    status = models.CharField("Estado", max_length=3, choices=FollowUpStatus.choices, default=FollowUpStatus.PENDIENTE)
    responsible = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_followups")
    completed_at = models.DateTimeField("Completado en", null=True, blank=True)

    class Meta:
        db_table = "obs_followup"
        verbose_name = "Seguimiento"
        verbose_name_plural = "Seguimientos"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["observation", "status"], name="ix_obsfup_obs_status"),
            models.Index(fields=["due_at"], name="ix_obsfup_due"),
        ]

    def __str__(self) -> str:
        return f"FUP#{self.id} obs={self.observation_id} {self.title}"

    def mark_done(self):
        self.status = FollowUpStatus.CUMPLIDO
        self.completed_at = now_dt()
        self.save(update_fields=["status", "completed_at", "updated_at"])


class Action(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="actions")
    type = models.CharField("Tipo de acción", max_length=3, choices=ActionType.choices)
    description = models.TextField("Descripción", blank=True, default="")
    responsible = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_actions")
    due_at = models.DateTimeField("Fecha compromiso", null=True, blank=True)
    compliance = models.CharField("Cumplimiento", max_length=3, choices=Compliance.choices, default=Compliance.NO_APLICA)
    fulfilled_at = models.DateTimeField("Cumplido en", null=True, blank=True)

    class Meta:
        db_table = "obs_action"
        verbose_name = "Acción"
        verbose_name_plural = "Acciones"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["observation", "type"], name="ix_obsact_obs_type"),
            models.Index(fields=["due_at"], name="ix_obsact_due"),
        ]

    def __str__(self) -> str:
        return f"ACT#{self.id} obs={self.observation_id} {self.get_type_display()}"

    def mark_fulfilled(self, compliance: str = Compliance.TOTAL):
        self.compliance = compliance
        self.fulfilled_at = now_dt()
        self.save(update_fields=["compliance", "fulfilled_at", "updated_at"])


# ======================================================
# Derivaciones (enlazables a otros módulos o externos)
# ======================================================
class Referral(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="referrals")
    type = models.CharField("Tipo de derivación", max_length=3, choices=ReferralType.choices)

    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    target_object = GenericForeignKey("target_ct", "target_id")

    notes = models.TextField("Notas", blank=True, default="")

    class Meta:
        db_table = "obs_referral"
        verbose_name = "Derivación"
        verbose_name_plural = "Derivaciones"
        indexes = [
            models.Index(fields=["observation", "type"], name="ix_obsref_obs_type"),
            models.Index(fields=["target_ct", "target_id"], name="ix_obsref_target"),
        ]

    def __str__(self) -> str:
        return f"REF#{self.id} obs={self.observation_id} {self.get_type_display()}"


# ======================================================
# Bitácora de compartición / auditoría
# ======================================================
class ShareLog(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="share_logs")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_shares")
    audience = models.CharField("Audiencia", max_length=80, help_text="p.ej., 'apoderados', 'equipo curso', 'orientación'")
    reason = models.CharField("Motivo", max_length=140, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")
    shared_at = models.DateTimeField("Fecha de compartición", default=now_dt)

    class Meta:
        db_table = "obs_share_log"
        verbose_name = "Bitácora de compartición"
        verbose_name_plural = "Bitácoras de compartición"
        ordering = ("-shared_at",)
        indexes = [
            models.Index(fields=["observation", "audience"], name="ix_obsshare_obs_aud"),
            models.Index(fields=["shared_at"], name="ix_obsshare_when"),
        ]

    def __str__(self) -> str:
        return f"SHARE#{self.id} obs={self.observation_id} -> {self.audience}"
