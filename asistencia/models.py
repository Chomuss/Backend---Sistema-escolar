# apps/asistencia/models.py
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


# ======================================================
# Utilidades / Base
# ======================================================
def get_student_model_label() -> str:
    """
    Devuelve el modelo de estudiante configurado en settings o usa el fallback por defecto.
    """
    return getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")


class TimeStampedModel(models.Model):
    """
    Base con timestamps y campos de auditoría (creado/actualizado por usuario).
    """
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="%(class)s_created",
        verbose_name="Creado por"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="%(class)s_updated",
        verbose_name="Actualizado por"
    )

    class Meta:
        abstract = True


# ======================================================
# Choices (Estados)
# ======================================================
class AttendanceStatus(models.TextChoices):
    PRESENTE = "P", "Presente"
    AUSENTE = "A", "Ausente"
    ATRASO = "T", "Atraso"
    JUSTIFICADA = "J", "Justificada"
    EXIMIDA = "E", "Eximida"             # Permiso institucional
    SUSPENDIDA = "S", "Suspendida"


class JustificationStatus(models.TextChoices):
    PENDIENTE = "PEN", "Pendiente"
    APROBADA = "APR", "Aprobada"
    RECHAZADA = "REC", "Rechazada"
    ANULADA = "ANU", "Anulada"


class JustificationCategory(models.TextChoices):
    MEDICA = "MED", "Médica"
    PERSONAL = "PER", "Personal/Familiar"
    INSTITUCIONAL = "INS", "Institucional"
    OTRO = "OTR", "Otro"


# ======================================================
# Sesión de Asistencia
# ======================================================
class AttendanceSessionQS(models.QuerySet):
    def open(self):
        return self.filter(is_closed=False)

    def closed(self):
        return self.filter(is_closed=True)


class AttendanceSessionManager(models.Manager):
    def get_queryset(self):
        return AttendanceSessionQS(self.model, using=self._db)

    def open(self):
        return self.get_queryset().open()

    def closed(self):
        return self.get_queryset().closed()


class AttendanceSession(TimeStampedModel):
    """
    Representa una sesión de asistencia (por día y bloque o rango horario).
    """
    period = models.ForeignKey(
        "academico.AcademicPeriod",
        on_delete=models.PROTECT,
        related_name="attendance_sessions",
        verbose_name="Período"
    )
    course_subject = models.ForeignKey(
        "academico.CourseSubject",
        on_delete=models.PROTECT,
        related_name="attendance_sessions",
        verbose_name="Curso–Asignatura"
    )
    date = models.DateField("Fecha", default=timezone.localdate)
    block_code = models.CharField(
        "Bloque",
        max_length=10,
        blank=True,
        default="",
        help_text='Opcional. Ej.: "B3". Usa esto si trabajas por bloques fijos.'
    )
    start_time = models.TimeField("Inicio", null=True, blank=True)
    end_time = models.TimeField("Fin", null=True, blank=True)
    planned_students = models.PositiveIntegerField(
        "Estudiantes esperados", default=0,
        validators=[MinValueValidator(0), MaxValueValidator(60)]
    )
    taken_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="attendance_taken",
        verbose_name="Tomada por"
    )
    is_closed = models.BooleanField("Cerrada", default=False)
    closed_at = models.DateTimeField("Cerrada en", null=True, blank=True)
    notes = models.TextField("Notas", blank=True, default="")

    objects = AttendanceSessionManager()

    class Meta:
        verbose_name = "Sesión de Asistencia"
        verbose_name_plural = "Sesiones de Asistencia"
        ordering = ["-date", "course_subject__course__grade", "course_subject__course__section"]
        db_table = "att_session"
        constraints = [
            models.CheckConstraint(
                check=models.Q(end_time__isnull=True)
                | models.Q(start_time__isnull=True)
                | models.Q(end_time__gte=models.F("start_time")),
                name="ck_att_time_valid",
            ),
            models.UniqueConstraint(
                fields=["course_subject", "date", "block_code"],
                name="uq_att_session_cs_date_block",
                condition=models.Q(block_code__gt=""),
            ),
            models.UniqueConstraint(
                fields=["course_subject", "date", "start_time", "end_time"],
                name="uq_att_session_cs_date_time",
                condition=models.Q(start_time__isnull=False, end_time__isnull=False),
            ),
        ]
        indexes = [
            models.Index(fields=["period", "date"], name="ix_att_period_date"),
            models.Index(fields=["course_subject", "date"], name="ix_att_cs_date"),
        ]

    def clean(self):
        if not self.block_code and (self.start_time is None or self.end_time is None):
            raise ValidationError("Debe indicar 'block_code' o un rango horario.")
        if self.start_time and self.end_time and self.end_time < self.start_time:
            raise ValidationError("La hora de fin no puede ser anterior a la de inicio.")
        if self.period_id and self.course_subject_id:
            if self.period_id != self.course_subject.course.period_id:
                raise ValidationError("El período debe coincidir con el del Curso–Asignatura.")

    def close(self, by_user=None):
        if self.is_closed:
            return
        self.is_closed = True
        self.closed_at = timezone.now()
        if by_user and not self.taken_by_id:
            self.taken_by = by_user
        self.full_clean()
        self.save(update_fields=["is_closed", "closed_at", "taken_by"])

    def __str__(self):
        ref = self.block_code or f"{self.start_time}-{self.end_time}"
        return f"{self.course_subject} · {self.date} · {ref}"


# ======================================================
# Justificaciones de Inasistencia
# ======================================================
def evidence_upload_path(instance: AttendanceJustification, filename: str) -> str:
    dt = timezone.now()
    return f"justificaciones/{instance.student_id}/{dt:%Y}/{dt:%m}/{filename}"


class AttendanceJustification(TimeStampedModel):
    student = models.ForeignKey(
        get_student_model_label(), on_delete=models.CASCADE,
        related_name="attendance_justifications", verbose_name="Estudiante"
    )
    session = models.ForeignKey(
        AttendanceSession, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="justifications",
        verbose_name="Sesión (opcional)"
    )
    date = models.DateField("Fecha afectada", help_text="Si no indicas sesión, se usa la fecha.")
    category = models.CharField("Categoría", max_length=3, choices=JustificationCategory.choices, default=JustificationCategory.OTRO)
    reason = models.TextField("Motivo", blank=True, default="")
    evidence = models.FileField("Evidencia", upload_to=evidence_upload_path, null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="attendance_just_submitted",
        verbose_name="Ingresado por"
    )
    status = models.CharField("Estado", max_length=3, choices=JustificationStatus.choices, default=JustificationStatus.PENDIENTE)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="attendance_just_decided",
        verbose_name="Resuelto por"
    )
    decided_at = models.DateTimeField("Resuelto en", null=True, blank=True)
    decision_notes = models.TextField("Notas de resolución", blank=True, default="")

    class Meta:
        verbose_name = "Justificación de Asistencia"
        verbose_name_plural = "Justificaciones de Asistencia"
        ordering = ["-created_at"]
        db_table = "att_justification"
        indexes = [
            models.Index(fields=["student", "date"], name="ix_attjust_student_date"),
            models.Index(fields=["status"], name="ix_attjust_status"),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(status__in=[c for c, _ in JustificationStatus.choices]),
                name="ck_attjust_status_valid",
            ),
        ]

    def approve(self, by_user, notes=""):
        self.status = JustificationStatus.APROBADA
        self.decided_by = by_user
        self.decided_at = timezone.now()
        self.decision_notes = notes
        self.full_clean()
        self.save()

    def reject(self, by_user, notes=""):
        self.status = JustificationStatus.RECHAZADA
        self.decided_by = by_user
        self.decided_at = timezone.now()
        self.decision_notes = notes
        self.full_clean()
        self.save()

    def annul(self, by_user, notes=""):
        self.status = JustificationStatus.ANULADA
        self.decided_by = by_user
        self.decided_at = timezone.now()
        self.decision_notes = notes
        self.full_clean()
        self.save()

    def clean(self):
        if self.session_id and self.date != self.session.date:
            raise ValidationError("La fecha de la justificación debe coincidir con la fecha de la sesión.")
        if self.status not in JustificationStatus.values:
            raise ValidationError("Estado de justificación inválido.")

    def __str__(self):
        return f"Justificación {self.get_status_display()} · Alumno {self.student_id} · {self.date}"


# ======================================================
# Registro de Asistencia por Alumno
# ======================================================
class AttendanceRecord(TimeStampedModel):
    session = models.ForeignKey(
        AttendanceSession, on_delete=models.CASCADE,
        related_name="records", verbose_name="Sesión"
    )
    student = models.ForeignKey(
        get_student_model_label(), on_delete=models.CASCADE,
        related_name="attendance_records", verbose_name="Estudiante"
    )
    status = models.CharField("Estado", max_length=1, choices=AttendanceStatus.choices, default=AttendanceStatus.PRESENTE)
    minutes_late = models.PositiveSmallIntegerField(
        "Min. atraso", default=0, validators=[MinValueValidator(0), MaxValueValidator(120)]
    )
    justification = models.ForeignKey(
        AttendanceJustification, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="records", verbose_name="Justificación"
    )
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Registro de Asistencia"
        verbose_name_plural = "Registros de Asistencia"
        db_table = "att_record"
        ordering = ["student_id"]
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="uq_att_record_session_student"),
            models.CheckConstraint(check=models.Q(minutes_late__gte=0), name="ck_att_minutes_pos"),
        ]
        indexes = [
            models.Index(fields=["session"], name="ix_attrec_session"),
            models.Index(fields=["student"], name="ix_attrec_student"),
            models.Index(fields=["status"], name="ix_attrec_status"),
        ]

    def clean(self):
        # --- Validación de estado "Atraso" ---
        if self.status == AttendanceStatus.ATRASO and self.minutes_late == 0:
            raise ValidationError("Para estado 'Atraso' debe indicar minutos > 0.")

        # --- Validación de estado "Justificada" ---
        if self.status == AttendanceStatus.JUSTIFICADA:
            if not self.justification_id:
                raise ValidationError("Debe adjuntar una justificación si el estado es 'Justificada'.")
            if self.justification.status != JustificationStatus.APROBADA:
                raise ValidationError("Solo se pueden marcar como 'Justificada' con evidencia aprobada.")

        # --- Coherencia entre justificación y sesión ---
        if self.justification_id and self.justification.session_id:
            if self.justification.session_id != self.session_id:
                raise ValidationError("La justificación pertenece a otra sesión.")

    def __str__(self):
        return f"{self.student_id} · {self.session_id} · {self.get_status_display()}"


# ======================================================
# Servicios
# ======================================================
class AttendanceService:
    @staticmethod
    def can_edit_session(session: AttendanceSession, user) -> bool:
        if session.is_closed:
            return False
        if getattr(user, "is_staff", False):
            return True
        # Extensible a validación de docente, jefe de curso, etc.
        return True

    @staticmethod
    def close_session(session: AttendanceSession, user):
        if not AttendanceService.can_edit_session(session, user):
            raise PermissionDenied("No tiene permiso para cerrar la sesión.")
        session.close(by_user=user)

    @staticmethod
    def apply_justification(record: AttendanceRecord, justification: AttendanceJustification):
        if justification.status != JustificationStatus.APROBADA:
            raise ValidationError("La justificación debe estar aprobada.")
        if justification.session_id and justification.session_id != record.session_id:
            raise ValidationError("La justificación pertenece a otra sesión.")
        if not justification.session_id and justification.date != record.session.date:
            raise ValidationError("La fecha de la justificación no coincide con la sesión.")
        record.status = AttendanceStatus.JUSTIFICADA
        record.justification = justification
        record.full_clean()
        record.save(update_fields=["status", "justification", "updated_at"])


