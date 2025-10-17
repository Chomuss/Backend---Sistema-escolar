# apps/pda/models.py
from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .choices import (
    AttendanceMark,
    CommunicationAudience,
    CommunicationChannel,
    ConsentStatus,
    ExitType,
    ObjectiveDomain,
    ObjectiveStatus,
    PlanStatus,
    Priority,
    ReferralReason,
    ReferralStatus,
    ReviewOutcome,
    RiskLevel,
    SessionStatus,
    SessionType,
)


# =========================
# Helpers para modelos FK
# =========================
def get_student_model_label() -> str:
    # Mantén un único lugar de verdad para el Student
    return getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")

def get_course_model_label() -> str:
    return getattr(settings, "ACADEMICO_COURSE_MODEL", "academico.Course")


# ======================================================
# Base
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Derivación / Admisión
# ======================================================
class Referral(TimeStampedModel):
    """
    Derivación al Programa de Apoyo: motivos, prioridad y estado.
    """
    student = models.ForeignKey(
        get_student_model_label(), on_delete=models.PROTECT,
        related_name="pda_referrals", verbose_name="Estudiante"
    )
    course = models.ForeignKey(
        get_course_model_label(), on_delete=models.SET_NULL,
        null=True, blank=True, related_name="pda_referrals", verbose_name="Curso"
    )
    referred_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pda_referrals_made", verbose_name="Derivado por"
    )
    co_referred_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="pda_coreferrals_made", verbose_name="Co-derivado por"
    )

    status = models.CharField("Estado", max_length=3, choices=ReferralStatus.choices, default=ReferralStatus.NEW)
    priority = models.CharField("Prioridad", max_length=3, choices=Priority.choices, default=Priority.MEDIUM)

    reasons = models.JSONField("Motivos (códigos)", default=list, blank=True, help_text="Lista de códigos de ReferralReason")
    other_reason = models.CharField("Otro motivo (detalle)", max_length=250, blank=True, default="")

    description = models.TextField("Descripción/observación inicial", blank=True, default="")
    attachments_meta = models.JSONField("Adjuntos (meta)", null=True, blank=True, help_text="Opcional, metadata de adjuntos si no usas PDADocument")

    # Consentimiento apoderado (puede gestionarse en Intake también)
    consent_status = models.CharField("Consentimiento", max_length=3, choices=ConsentStatus.choices, default=ConsentStatus.NOT_REQUESTED)
    consent_at = models.DateTimeField("Fecha consentimiento", null=True, blank=True)

    # Fechas clave
    referred_at = models.DateTimeField("Fecha de derivación", default=timezone.now)
    first_response_at = models.DateTimeField("Primera respuesta", null=True, blank=True)

    class Meta:
        db_table = "pda_referral"
        verbose_name = "Derivación PDA"
        verbose_name_plural = "Derivaciones PDA"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "priority"], name="ix_ref_status_priority"),
            models.Index(fields=["student", "status"], name="ix_ref_student_status"),
        ]

    def __str__(self) -> str:
        return f"{self.student} · {self.get_status_display()} ({self.get_priority_display()})"

    def reason_labels(self) -> list[str]:
        m = dict(ReferralReason.choices)
        return [m.get(code, code) for code in (self.reasons or [])]


class IntakeAssessment(TimeStampedModel):
    """
    Evaluación inicial / admisión: screening, instrumentos, conclusiones.
    """
    referral = models.OneToOneField(
        Referral, on_delete=models.CASCADE, related_name="intake", verbose_name="Derivación"
    )
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_intakes_done", verbose_name="Profesional evaluador"
    )

    screening_date = models.DateTimeField("Fecha de screening", default=timezone.now)
    instruments = models.JSONField("Instrumentos/Resultados", default=dict, blank=True)
    findings = models.TextField("Conclusiones/diagnóstico pedagógico", blank=True, default="")
    agreements = models.TextField("Acuerdos con apoderado", blank=True, default="")

    consent_status = models.CharField("Consentimiento", max_length=3, choices=ConsentStatus.choices, default=ConsentStatus.NOT_REQUESTED)
    consent_document = models.FileField("Documento de consentimiento", upload_to="pda/consent/%Y/%m/", null=True, blank=True)
    consent_guardian_name = models.CharField("Nombre apoderado", max_length=150, blank=True, default="")

    class Meta:
        db_table = "pda_intake"
        verbose_name = "Evaluación inicial PDA"
        verbose_name_plural = "Evaluaciones iniciales PDA"
        ordering = ("-screening_date",)

    def __str__(self) -> str:
        return f"Intake #{self.id} · {self.referral.student}"


# ======================================================
# Plan Individual de Apoyo (PIA) y objetivos
# ======================================================
class SupportPlan(TimeStampedModel):
    """
    PIA: plan activo para el estudiante. Por política: **un PIA activo a la vez**.
    """
    referral = models.ForeignKey(
        Referral, on_delete=models.CASCADE, related_name="plans", verbose_name="Derivación"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_plans_owned", verbose_name="Profesional a cargo"
    )

    status = models.CharField("Estado", max_length=3, choices=PlanStatus.choices, default=PlanStatus.DRAFT)
    start_date = models.DateField("Inicio", null=True, blank=True)
    end_date = models.DateField("Término", null=True, blank=True)
    review_every_weeks = models.PositiveIntegerField(
        "Revisión cada (semanas)", default=8,
        validators=[MinValueValidator(1), MaxValueValidator(52)]
    )

    accommodations = models.JSONField("Adecuaciones (codes)", default=list, blank=True, help_text="Códigos de AccommodationType")
    strategies = models.JSONField("Estrategias (codes)", default=list, blank=True, help_text="Códigos de StrategyType")
    notes = models.TextField("Notas generales", blank=True, default="")

    class Meta:
        db_table = "pda_plan"
        verbose_name = "Plan de Apoyo (PIA)"
        verbose_name_plural = "Planes de Apoyo (PIA)"
        ordering = ("-created_at",)
        constraints = [
            # Un PIA activo por estudiante (vía referral->student), condición (no deferrable)
            models.UniqueConstraint(
                fields=["referral"],
                condition=models.Q(status__in=[PlanStatus.ACTIVE, PlanStatus.ON_HOLD]),
                name="uq_active_plan_per_referral",
            ),
        ]
        indexes = [
            models.Index(fields=["status"], name="ix_plan_status"),
            models.Index(fields=["owner"], name="ix_plan_owner"),
        ]

    def __str__(self) -> str:
        return f"PIA #{self.id} · {self.referral.student} · {self.get_status_display()}"

    @property
    def student(self):
        return self.referral.student

    def is_active(self) -> bool:
        return self.status in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD)


class PlanObjective(TimeStampedModel):
    """
    Objetivo SMART del PIA.
    """
    plan = models.ForeignKey(
        SupportPlan, on_delete=models.CASCADE, related_name="objectives", verbose_name="Plan (PIA)"
    )
    domain = models.CharField("Dominio/área", max_length=3, choices=ObjectiveDomain.choices, default=ObjectiveDomain.OTHER)
    title = models.CharField("Objetivo", max_length=200)
    description = models.TextField("Descripción/criterios", blank=True, default="")
    subject = models.CharField("Asignatura/competencia", max_length=120, blank=True, default="")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="pda_objectives_teacher", verbose_name="Docente vinculado"
    )

    baseline = models.DecimalField("Línea base", max_digits=5, decimal_places=2, null=True, blank=True)
    target = models.DecimalField("Meta esperada", max_digits=5, decimal_places=2, null=True, blank=True)
    metric_unit = models.CharField("Unidad métrica", max_length=50, blank=True, default="% / puntos / rúbrica")

    status = models.CharField("Estado", max_length=3, choices=ObjectiveStatus.choices, default=ObjectiveStatus.OPEN)
    due_date = models.DateField("Fecha objetivo", null=True, blank=True)
    progress_percent = models.DecimalField(
        "Avance (%)", max_digits=5, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    progress_notes = models.TextField("Notas de avance", blank=True, default="")

    class Meta:
        db_table = "pda_objective"
        verbose_name = "Objetivo PIA"
        verbose_name_plural = "Objetivos PIA"
        ordering = ("plan", "domain", "-created_at")
        indexes = [
            models.Index(fields=["plan", "status"], name="ix_obj_plan_status"),
            models.Index(fields=["teacher"], name="ix_obj_teacher"),
        ]

    def __str__(self) -> str:
        return f"Obj#{self.id} · {self.title[:40]}…"


# ======================================================
# Sesiones y asistencia
# ======================================================
class Session(TimeStampedModel):
    """
    Sesión de apoyo (individual o grupal).
    Puede relacionarse al PIA o directamente a la derivación (si aún no hay plan).
    """
    plan = models.ForeignKey(
        SupportPlan, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sessions", verbose_name="Plan (PIA)"
    )
    referral = models.ForeignKey(
        Referral, on_delete=models.PROTECT, related_name="sessions", verbose_name="Derivación"
    )

    type = models.CharField("Tipo", max_length=3, choices=SessionType.choices, default=SessionType.INDIVIDUAL)
    status = models.CharField("Estado", max_length=3, choices=SessionStatus.choices, default=SessionStatus.SCHEDULED)

    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Término")
    room = models.ForeignKey(
        "salas.Room", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="pda_sessions", verbose_name="Sala"
    )

    professional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_sessions_as_pro", verbose_name="Profesional a cargo"
    )
    co_professional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="pda_sessions_as_copro", verbose_name="Co-profesional"
    )

    objectives = models.ManyToManyField(PlanObjective, blank=True, related_name="sessions", verbose_name="Objetivos trabajados")

    notes = models.TextField("Notas sesión", blank=True, default="")
    materials = models.TextField("Materiales/recursos", blank=True, default="")
    homework = models.TextField("Tareas/compromisos", blank=True, default="")

    class Meta:
        db_table = "pda_session"
        verbose_name = "Sesión PDA"
        verbose_name_plural = "Sesiones PDA"
        ordering = ("-start",)
        constraints = [
            models.CheckConstraint(check=models.Q(end__gt=models.F("start")), name="ck_pda_session_range"),
        ]
        indexes = [
            models.Index(fields=["referral", "start", "end"], name="ix_session_ref_range"),
            models.Index(fields=["professional", "start"], name="ix_session_pro_start"),
            models.Index(fields=["status"], name="ix_session_status"),
        ]

    def __str__(self) -> str:
        return f"Ses#{self.id} · {self.get_type_display()} · {self.start:%Y-%m-%d %H:%M}"

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def student(self):
        return self.referral.student


class SessionAttendance(TimeStampedModel):
    """
    Registro de asistencia por alumno (soporta sesiones grupales).
    """
    session = models.ForeignKey(
        Session, on_delete=models.CASCADE, related_name="attendances", verbose_name="Sesión"
    )
    student = models.ForeignKey(
        get_student_model_label(), on_delete=models.PROTECT,
        related_name="pda_attendances", verbose_name="Estudiante"
    )
    mark = models.CharField("Marcación", max_length=1, choices=AttendanceMark.choices, default=AttendanceMark.PRESENT)
    notes = models.CharField("Notas", max_length=250, blank=True, default="")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_attendance_recorded", verbose_name="Registrado por"
    )

    class Meta:
        db_table = "pda_session_attendance"
        verbose_name = "Asistencia sesión PDA"
        verbose_name_plural = "Asistencias sesión PDA"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="uq_attendance_session_student"),
        ]
        indexes = [
            models.Index(fields=["student", "session"], name="ix_att_student_session"),
        ]

    def __str__(self) -> str:
        return f"{self.student} · {self.session_id} · {self.get_mark_display()}"


# ======================================================
# Comunicaciones y Revisiones
# ======================================================
class GuardianCommunication(TimeStampedModel):
    """
    Comunicación con apoderado/docente/estudiante. Vinculable a derivación o plan.
    """
    referral = models.ForeignKey(
        Referral, on_delete=models.CASCADE, related_name="communications", verbose_name="Derivación"
    )
    plan = models.ForeignKey(
        SupportPlan, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="communications", verbose_name="Plan (PIA)"
    )

    audience = models.CharField("A quién", max_length=3, choices=CommunicationAudience.choices, default=CommunicationAudience.GUARDIAN)
    channel = models.CharField("Canal", max_length=3, choices=CommunicationChannel.choices, default=CommunicationChannel.PLATFORM)

    subject = models.CharField("Asunto", max_length=160)
    summary = models.TextField("Resumen", blank=True, default="")
    communication_at = models.DateTimeField("Fecha comunicación", default=timezone.now)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_communications_by", verbose_name="Realizada por"
    )

    class Meta:
        db_table = "pda_communication"
        verbose_name = "Comunicación PDA"
        verbose_name_plural = "Comunicaciones PDA"
        ordering = ("-communication_at",)
        indexes = [
            models.Index(fields=["referral", "communication_at"], name="ix_comm_ref_date"),
            models.Index(fields=["audience", "channel"], name="ix_comm_aud_chn"),
        ]

    def __str__(self) -> str:
        return f"Com#{self.id} · {self.get_audience_display()} · {self.subject[:30]}…"


class ProgressReview(TimeStampedModel):
    """
    Revisión de avance periódica del PIA.
    """
    plan = models.ForeignKey(
        SupportPlan, on_delete=models.CASCADE, related_name="reviews", verbose_name="Plan (PIA)"
    )
    reviewed_at = models.DateTimeField("Fecha de revisión", default=timezone.now)
    outcome = models.CharField("Resultado", max_length=3, choices=ReviewOutcome.choices, default=ReviewOutcome.CONTINUE)
    summary = models.TextField("Resumen/análisis", blank=True, default="")
    recommendations = models.TextField("Recomendaciones/ajustes", blank=True, default="")
    next_review_at = models.DateTimeField("Próxima revisión", null=True, blank=True)

    class Meta:
        db_table = "pda_review"
        verbose_name = "Revisión de avance PIA"
        verbose_name_plural = "Revisiones de avance PIA"
        ordering = ("-reviewed_at",)
        indexes = [
            models.Index(fields=["plan", "reviewed_at"], name="ix_rev_plan_date"),
        ]

    def __str__(self) -> str:
        return f"Rev#{self.id} · {self.plan_id} · {self.get_outcome_display()}"


# ======================================================
# Cierre/Alta
# ======================================================
class ClosureReport(TimeStampedModel):
    """
    Informe de cierre/alta del PIA.
    """
    plan = models.OneToOneField(
        SupportPlan, on_delete=models.CASCADE, related_name="closure", verbose_name="Plan (PIA)"
    )
    exit_type = models.CharField("Tipo de alta/cierre", max_length=3, choices=ExitType.choices, default=ExitType.DISCHARGE_SUCCESS)
    exit_date = models.DateField("Fecha de salida", default=timezone.localdate)
    risk_level = models.CharField("Nivel de riesgo residual", max_length=3, choices=RiskLevel.choices, default=RiskLevel.LOW)

    results_summary = models.TextField("Resultados/Logros", blank=True, default="")
    recommendations = models.TextField("Recomendaciones finales", blank=True, default="")
    delivered_to_guardian = models.BooleanField("Entregado a apoderado", default=False)
    delivered_at = models.DateTimeField("Fecha entrega informe", null=True, blank=True)

    class Meta:
        db_table = "pda_closure"
        verbose_name = "Cierre/Alta PIA"
        verbose_name_plural = "Cierres/Altas PIA"

    def __str__(self) -> str:
        return f"Cierre PIA #{self.plan_id} · {self.get_exit_type_display()}"


# ======================================================
# Adjuntos genéricos (opcional pero útil)
# ======================================================
def pda_upload_to(instance: PDADocument, filename: str) -> str:
    ts = timezone.localtime()
    model = instance.content_type.model if instance.content_type_id else "generic"
    oid = instance.object_id or "new"
    return f"pda/{model}/{oid}/{ts:%Y/%m}/{filename}"

class PDADocument(TimeStampedModel):
    """
    Adjunta archivos a cualquier entidad de PDA (Referral, Intake, Plan, Objective, Session, Review, Closure).
    """
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="pda_docs")
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")

    file = models.FileField("Archivo", upload_to=pda_upload_to)
    title = models.CharField("Título", max_length=160, blank=True, default="")
    notes = models.CharField("Notas", max_length=250, blank=True, default="")

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="pda_docs_uploaded", verbose_name="Subido por"
    )

    class Meta:
        db_table = "pda_document"
        verbose_name = "Documento PDA"
        verbose_name_plural = "Documentos PDA"
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return self.title or (self.file.name.split("/")[-1] if self.file else f"doc#{self.id}")
