from __future__ import annotations

from datetime import time

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse


# =====================================================
# Helpers y base
# =====================================================
def get_room_model_label() -> str:
    return getattr(settings, "ROOM_MODEL", "salas.Room")


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class WeekDay(models.IntegerChoices):
    LUNES = 0, "Lunes"
    MARTES = 1, "Martes"
    MIERCOLES = 2, "Miércoles"
    JUEVES = 3, "Jueves"
    VIERNES = 4, "Viernes"
    SABADO = 5, "Sábado"
    DOMINGO = 6, "Domingo"


# =====================================================
# Modelo Sala
# =====================================================
class Room(models.Model):
    name = models.CharField("Nombre", max_length=60, unique=True)
    building = models.CharField("Edificio", max_length=60, blank=True, default="")
    capacity = models.PositiveIntegerField("Capacidad", default=30)
    resources = models.CharField("Recursos", max_length=240, blank=True, default="")
    active = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Sala"
        verbose_name_plural = "Salas"
        ordering = ("building", "name")
        db_table = "rooms"

    def __str__(self):
        b = f"{self.building} · " if self.building else ""
        return f"{b}{self.name} (cap {self.capacity})"


# =====================================================
# Bloques de tiempo por período
# =====================================================
class TimeBlock(TimeStampedModel):
    period = models.ForeignKey(
        "academico.AcademicPeriod", on_delete=models.PROTECT,
        related_name="time_blocks", verbose_name="Período"
    )
    code = models.CharField("Código", max_length=10, help_text='Ej.: "B1"')
    start_time = models.TimeField("Inicio")
    end_time = models.TimeField("Fin")
    label = models.CharField("Etiqueta visible", max_length=40, blank=True, default="")

    class Meta:
        verbose_name = "Bloque Horario"
        verbose_name_plural = "Bloques Horarios"
        ordering = ["period__start_date", "start_time", "code"]
        db_table = "sch_time_block"
        constraints = [
            models.CheckConstraint(
                check=models.Q(end_time__gt=models.F("start_time")),
                name="ck_tb_time_pos",
            ),
            models.UniqueConstraint(
                fields=["period", "code"],
                name="uq_tb_period_code",
            ),
        ]
        indexes = [
            models.Index(fields=["period", "start_time"], name="ix_tb_period_start"),
        ]

    def clean(self):
        if self.end_time <= self.start_time:
            raise ValidationError("La hora de fin debe ser posterior a la de inicio.")

    def __str__(self):
        text = self.label or self.code
        return f"{text} {self.start_time}-{self.end_time} · {self.period}"


# =====================================================
# Semanal: línea por curso–asignatura/día/bloque
# =====================================================
class WeeklySlot(TimeStampedModel):
    period = models.ForeignKey(
        "academico.AcademicPeriod", on_delete=models.PROTECT,
        related_name="weekly_slots", verbose_name="Período"
    )
    course_subject = models.ForeignKey(
        "academico.CourseSubject", on_delete=models.PROTECT,
        related_name="weekly_slots", verbose_name="Curso–Asignatura"
    )
    day_of_week = models.PositiveSmallIntegerField(
        "Día de semana", choices=WeekDay.choices,
        validators=[MinValueValidator(0), MaxValueValidator(6)]
    )

    time_block = models.ForeignKey(
        TimeBlock, on_delete=models.PROTECT, null=True, blank=True,
        related_name="weekly_slots", verbose_name="Bloque"
    )
    start_time = models.TimeField("Inicio", null=True, blank=True)
    end_time = models.TimeField("Fin", null=True, blank=True)

    room = models.ForeignKey(
        get_room_model_label(), on_delete=models.SET_NULL,
        null=True, blank=True, related_name="weekly_slots", verbose_name="Sala"
    )
    teacher_override = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="weekly_slots_override",
        verbose_name="Docente (override)"
    )

    is_active = models.BooleanField("Activo", default=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Slot Semanal"
        verbose_name_plural = "Slots Semanales"
        db_table = "sch_weekly_slot"
        ordering = ["period__start_date", "day_of_week", "start_time", "time_block__start_time"]
        constraints = [
            models.CheckConstraint(
                check=(
                    (models.Q(time_block__isnull=False) & models.Q(start_time__isnull=True) & models.Q(end_time__isnull=True)) |
                    (models.Q(time_block__isnull=True) & models.Q(start_time__isnull=False) & models.Q(end_time__isnull=False))
                ),
                name="ck_ws_block_xor_time",
            ),
        ]
        indexes = [
            models.Index(fields=["period", "day_of_week"], name="ix_ws_period_day"),
            models.Index(fields=["course_subject", "day_of_week"], name="ix_ws_cs_day"),
            models.Index(fields=["room", "day_of_week"], name="ix_ws_room_day"),
            models.Index(fields=["teacher_override", "day_of_week"], name="ix_ws_teacher_day"),
            models.Index(fields=["is_active"], name="ix_ws_active"),
        ]

    # --------- Propiedades ---------
    def _interval(self) -> tuple[time, time]:
        if self.time_block_id:
            return (self.time_block.start_time, self.time_block.end_time)
        return (self.start_time, self.end_time)

    @property
    def effective_teacher(self):
        """Devuelve el docente efectivo (override o del curso-asignatura)."""
        if self.teacher_override:
            return self.teacher_override
        return getattr(self.course_subject, "teacher", None)

    def get_absolute_url(self):
        return reverse("weeklyslot-detail", args=[str(self.id)])

    # --------- Validaciones ---------
    def clean(self):
        # Verificar coherencia de período
        if self.period_id and self.course_subject_id:
            cs_period_id = self.course_subject.course.period_id
            if self.period_id != cs_period_id:
                raise ValidationError("El período del slot debe coincidir con el del Curso–Asignatura.")

        # Validar bloque
        if self.time_block_id and self.time_block.period_id != self.period_id:
            raise ValidationError("El bloque pertenece a otro período.")

        start, end = self._interval()
        if not (start and end):
            raise ValidationError("Debe indicar horas de inicio y fin o un bloque válido.")
        if end <= start:
            raise ValidationError("La hora de fin debe ser posterior a la de inicio.")

        # --- Solapamiento con el mismo curso ---
        overlap_q = models.Q(
            day_of_week=self.day_of_week,
            period=self.period,
            is_active=True,
            course_subject__course=self.course_subject.course,
        ) & (
            models.Q(time_block__start_time__lt=end, time_block__end_time__gt=start) |
            models.Q(start_time__lt=end, end_time__gt=start)
        )
        qs = WeeklySlot.objects.filter(overlap_q)
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        if qs.exists():
            raise ValidationError("El Curso–Asignatura ya tiene un slot en ese horario.")

        # --- Solapamiento de sala ---
        if self.room_id and WeeklySlot.objects.exclude(pk=self.pk).filter(
            room=self.room, period=self.period, day_of_week=self.day_of_week,
            is_active=True,
        ).filter(
            models.Q(time_block__start_time__lt=end, time_block__end_time__gt=start) |
            models.Q(start_time__lt=end, end_time__gt=start)
        ).exists():
            raise ValidationError("La sala está ocupada en ese horario.")

        # --- Solapamiento de docente ---
        if self.teacher_override_id and WeeklySlot.objects.exclude(pk=self.pk).filter(
            teacher_override=self.teacher_override,
            period=self.period,
            day_of_week=self.day_of_week,
            is_active=True,
        ).filter(
            models.Q(time_block__start_time__lt=end, time_block__end_time__gt=start) |
            models.Q(start_time__lt=end, end_time__gt=start)
        ).exists():
            raise ValidationError("El docente indicado ya tiene un slot en ese horario.")

    def __str__(self):
        start, end = self._interval()
        ref = self.time_block.code if self.time_block_id else f"{start}-{end}"
        return f"{self.course_subject} · {WeekDay(self.day_of_week).label} · {ref}"


# =====================================================
# Excepciones puntuales (cambio, reposición, cancelación)
# =====================================================
class ScheduleExceptionType(models.TextChoices):
    CANCELACION = "CAN", "Cancelación"
    CAMBIO_SALA = "SAL", "Cambio de Sala"
    CAMBIO_DOCENTE = "DOC", "Cambio de Docente"
    REPROGRAMACION = "REP", "Reprogramación"


class ScheduleException(TimeStampedModel):
    weekly_slot = models.ForeignKey(
        WeeklySlot, on_delete=models.CASCADE, related_name="exceptions", verbose_name="Slot base"
    )
    date = models.DateField("Fecha")
    type = models.CharField("Tipo", max_length=3, choices=ScheduleExceptionType.choices,
                            default=ScheduleExceptionType.CANCELACION)

    new_room = models.ForeignKey(
        get_room_model_label(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="schedule_exceptions", verbose_name="Nueva sala"
    )
    new_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="schedule_exceptions", verbose_name="Nuevo docente"
    )
    new_start_time = models.TimeField("Nuevo inicio", null=True, blank=True)
    new_end_time = models.TimeField("Nuevo fin", null=True, blank=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Excepción de Horario"
        verbose_name_plural = "Excepciones de Horario"
        db_table = "sch_exception"
        ordering = ["-date", "weekly_slot_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["weekly_slot", "date"],
                name="uq_se_slot_date",
            ),
            models.CheckConstraint(
                check=models.Q(new_end_time__isnull=True) | models.Q(new_start_time__isnull=True) |
                      models.Q(new_end_time__gt=models.F("new_start_time")),
                name="ck_se_time_pos",
            ),
        ]

    def clean(self):
        if self.type == ScheduleExceptionType.REPROGRAMACION:
            if not (self.new_start_time and self.new_end_time):
                raise ValidationError("Para reprogramación debe indicar nuevo inicio y fin.")
            if self.new_end_time <= self.new_start_time:
                raise ValidationError("La hora de fin reprogramada debe ser posterior a la de inicio.")

    def __str__(self):
        return f"{self.get_type_display()} · {self.weekly_slot} · {self.date}"


# =====================================================
# Registro de cambios automáticos
# =====================================================
class ScheduleLog(models.Model):
    slot = models.ForeignKey(WeeklySlot, on_delete=models.CASCADE, related_name="logs")
    action = models.CharField(max_length=30)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Log de Horario"
        verbose_name_plural = "Logs de Horario"
        db_table = "sch_log"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.action} - {self.slot}"

# =====================================================
# Disponibilidad Docente
# =====================================================
class TeacherAvailability(TimeStampedModel):
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="teacher_availabilities", verbose_name="Docente"
    )
    period = models.ForeignKey(
        "academico.AcademicPeriod", on_delete=models.PROTECT,
        related_name="teacher_availabilities", verbose_name="Período"
    )
    day_of_week = models.PositiveSmallIntegerField(
        "Día de semana", choices=WeekDay.choices,
        validators=[MinValueValidator(0), MaxValueValidator(6)]
    )
    start_time = models.TimeField("Inicio")
    end_time = models.TimeField("Fin")
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Disponibilidad docente"
        verbose_name_plural = "Disponibilidades docentes"
        db_table = "sch_teacher_availability"
        ordering = ("teacher", "day_of_week", "start_time")
        constraints = [
            models.CheckConstraint(
                check=models.Q(end_time__gt=models.F("start_time")),
                name="ta_end_gt_start",
            ),
            models.UniqueConstraint(
                fields=["teacher", "period", "day_of_week", "start_time", "end_time"],
                name="uniq_ta_teacher_period_day_start_end",
            ),
        ]

    def __str__(self) -> str:
        try:
            d = WeekDay(self.day_of_week).label
        except Exception:
            d = str(self.day_of_week)
        return f"{self.teacher} · {self.period} · {d} {self.start_time}-{self.end_time}"


# =====================================================
# Señales automáticas para registrar excepciones
# =====================================================

@receiver(post_save, sender=ScheduleException)
def log_schedule_exception(sender, instance, created, **kwargs):
    action = "Creada" if created else "Actualizada"
    ScheduleLog.objects.create(
        slot=instance.weekly_slot,
        action=f"Excepción {action}",
        notes=f"Tipo: {instance.get_type_display()} - Fecha: {instance.date}",
    )
