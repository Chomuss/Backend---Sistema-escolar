# apps/salas/models.py
from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from .choices import (
    AccessPolicy,
    ClosureReason,
    EquipmentKind,
    OccupancyStatus,
    ReservationPurpose,
    ReservationSource,
    ReservationStatus,
    RoomState,
    RoomType,
    SeatingLayout,
)


# ======================================================
# Base
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Catálogos y estructura
# ======================================================
class Building(TimeStampedModel):
    code = models.CharField("Código", max_length=16, unique=True)
    name = models.CharField("Nombre", max_length=120)
    address = models.CharField("Dirección", max_length=250, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")
    active = models.BooleanField("Activo", default=True)

    class Meta:
        db_table = "room_building"
        verbose_name = "Edificio"
        verbose_name_plural = "Edificios"
        ordering = ("code",)

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class RoomFeature(TimeStampedModel):
    """
    Características funcionales (no equipamiento físico individual).
    Ej: "Pizarra", "Buena ventilación", "Cortinas blackout", "Enchufes perimetrales".
    """
    name = models.CharField("Nombre", max_length=100, unique=True)
    slug = models.SlugField("Slug", max_length=100, unique=True)
    description = models.CharField("Descripción", max_length=250, blank=True, default="")
    active = models.BooleanField("Activa", default=True)

    class Meta:
        db_table = "room_feature"
        verbose_name = "Característica de sala"
        verbose_name_plural = "Características de sala"
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


def room_photo_upload_to(instance: RoomPhoto, filename: str) -> str:
    ts = timezone.localtime()
    rid = instance.room_id or "new"
    return f"salas/rooms/{rid}/{ts:%Y/%m}/{filename}"


class Room(TimeStampedModel):
    building = models.ForeignKey(Building, on_delete=models.PROTECT, related_name="rooms", verbose_name="Edificio")
    code = models.CharField("Código sala", max_length=32)
    name = models.CharField("Nombre/alias", max_length=120, blank=True, default="")
    type = models.CharField("Tipo", max_length=3, choices=RoomType.choices, default=RoomType.CLASSROOM)
    state = models.CharField("Estado", max_length=3, choices=RoomState.choices, default=RoomState.OPERATIONAL)
    floor = models.IntegerField("Piso", default=1)
    capacity = models.PositiveIntegerField("Capacidad", validators=[MinValueValidator(1)], default=30)
    seating_layout = models.CharField("Disposición de asientos", max_length=3, choices=SeatingLayout.choices, default=SeatingLayout.TRADITIONAL)
    wheelchair_access = models.BooleanField("Acceso silla de ruedas", default=True)

    access_policy = models.CharField("Política de acceso", max_length=3, choices=AccessPolicy.choices, default=AccessPolicy.OPEN)
    is_active = models.BooleanField("Activa", default=True)
    notes = models.TextField("Notas", blank=True, default="")

    # Gestión
    managers = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="managed_rooms", verbose_name="Administradores de sala"
    )
    features = models.ManyToManyField(RoomFeature, blank=True, related_name="rooms", verbose_name="Características")

    class Meta:
        db_table = "room_room"
        verbose_name = "Sala"
        verbose_name_plural = "Salas"
        ordering = ("building__code", "code")
        constraints = [
            # Capacidad > 0 asegurada por validador. Piso libre (puede ser negativo si subterráneo).
            models.UniqueConstraint(fields=["building", "code"], name="uq_room_building_code"),
        ]
        indexes = [
            models.Index(fields=["building", "type"], name="ix_room_building_type"),
            models.Index(fields=["state"], name="ix_room_state"),
            models.Index(fields=["access_policy"], name="ix_room_access"),
        ]

    def __str__(self) -> str:
        label = self.name.strip() or self.code
        return f"{self.building.code}-{self.code} ({label})"

    # Helpers
    @property
    def is_operational(self) -> bool:
        return self.state == RoomState.OPERATIONAL and self.is_active

    def display_label(self) -> str:
        return f"{self.building.code}-{self.code} · {self.name or self.get_type_display()}"

    def short_label(self) -> str:
        return f"{self.building.code}-{self.code}"


class RoomEquipment(TimeStampedModel):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="equipment", verbose_name="Sala")
    kind = models.CharField("Tipo", max_length=3, choices=EquipmentKind.choices)
    label = models.CharField("Etiqueta/Nombre", max_length=120, blank=True, default="")
    quantity = models.PositiveIntegerField("Cantidad", validators=[MinValueValidator(1)], default=1)
    is_fixed = models.BooleanField("Instalado fijo", default=True)
    serial_number = models.CharField("N° serie (si aplica)", max_length=120, blank=True, default="")
    notes = models.CharField("Notas", max_length=250, blank=True, default="")

    class Meta:
        db_table = "room_equipment"
        verbose_name = "Equipamiento de sala"
        verbose_name_plural = "Equipamiento de sala"
        ordering = ("room", "kind", "label")
        indexes = [
            models.Index(fields=["room", "kind"], name="ix_equipment_room_kind"),
        ]

    def __str__(self) -> str:
        base = dict(EquipmentKind.choices).get(self.kind, self.kind)
        extra = f" · {self.label}" if self.label else ""
        return f"{self.room.short_label()} · {base}{extra} x{self.quantity}"


class RoomPhoto(TimeStampedModel):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="photos", verbose_name="Sala")
    image = models.ImageField("Imagen", upload_to=room_photo_upload_to)
    title = models.CharField("Título", max_length=120, blank=True, default="")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="room_photos")

    class Meta:
        db_table = "room_photo"
        verbose_name = "Foto de sala"
        verbose_name_plural = "Fotos de sala"
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.room.short_label()} · {self.title or 'Foto'}"


# ======================================================
# Indisponibilidad (cierres)
# ======================================================
class RoomClosure(TimeStampedModel):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="closures", verbose_name="Sala")
    reason = models.CharField("Motivo", max_length=3, choices=ClosureReason.choices, default=ClosureReason.MAINTENANCE)
    title = models.CharField("Título", max_length=150, blank=True, default="")
    description = models.TextField("Descripción", blank=True, default="")

    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Término")

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="room_closures_created")

    class Meta:
        db_table = "room_closure"
        verbose_name = "Cierre de sala"
        verbose_name_plural = "Cierres de sala"
        ordering = ("-start",)
        constraints = [
            models.CheckConstraint(check=models.Q(end__gt=models.F("start")), name="ck_room_closure_time_range"),
        ]
        indexes = [
            models.Index(fields=["room", "start", "end"], name="ix_closure_room_range"),
            models.Index(fields=["reason"], name="ix_closure_reason"),
        ]

    def __str__(self) -> str:
        return f"{self.room.short_label()} · {self.get_reason_display()} ({self.start:%Y-%m-%d %H:%M} → {self.end:%H:%M})"


# ======================================================
# Reservas
# ======================================================
class RoomReservation(TimeStampedModel):
    """
    Reserva de sala:
    - Integra curso/profesor (cuando purpose=CLASS) y permite guardar una “instantánea” de alumnos.
    - La detección de conflictos (reservas/ cierres/ horarios) se realiza en validators/services.
    """
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="reservations", verbose_name="Sala")

    # Contexto académico (opcional)
    course = models.ForeignKey("academico.Course", on_delete=models.SET_NULL, null=True, blank=True, related_name="room_reservations", verbose_name="Curso")
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="room_reservations_as_teacher", verbose_name="Profesor")

    # Solicitud
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="room_reservations_requested", verbose_name="Solicitado por")
    purpose = models.CharField("Finalidad", max_length=3, choices=ReservationPurpose.choices, default=ReservationPurpose.CLASS)
    source = models.CharField("Origen", max_length=3, choices=ReservationSource.choices, default=ReservationSource.MANUAL)
    title = models.CharField("Título/Motivo", max_length=150, blank=True, default="")
    description = models.TextField("Descripción", blank=True, default="")

    # Horario
    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Término")

    # Estado
    status = models.CharField("Estado", max_length=3, choices=ReservationStatus.choices, default=ReservationStatus.PENDING)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="room_reservations_approved")
    approved_at = models.DateTimeField("Aprobado en", null=True, blank=True)

    # Control de asistencia/uso
    checkin_at = models.DateTimeField("Check-in", null=True, blank=True)
    checkout_at = models.DateTimeField("Check-out", null=True, blank=True)

    # Requisitos y capacidad
    expected_attendance = models.PositiveIntegerField("Asistencia estimada", validators=[MinValueValidator(1)], null=True, blank=True)
    requested_features = models.ManyToManyField(RoomFeature, blank=True, related_name="reservations", verbose_name="Características requeridas")

    # Instantánea de participantes (opcional): útil para evaluaciones/registro histórico
    students_snapshot = models.JSONField("Snapshot alumnos", null=True, blank=True, help_text="Listado/estructura ligera de alumnos al momento de crear la reserva (opcional).")

    class Meta:
        db_table = "room_reservation"
        verbose_name = "Reserva de sala"
        verbose_name_plural = "Reservas de sala"
        ordering = ("-start",)
        constraints = [
            models.CheckConstraint(check=models.Q(end__gt=models.F("start")), name="ck_room_res_time_range"),
        ]
        indexes = [
            models.Index(fields=["room", "start", "end"], name="ix_res_room_range"),
            models.Index(fields=["status"], name="ix_res_status"),
            models.Index(fields=["course"], name="ix_res_course"),
            models.Index(fields=["teacher"], name="ix_res_teacher"),
        ]

    def __str__(self) -> str:
        base = self.title or dict(ReservationPurpose.choices).get(self.purpose, self.purpose)
        return f"{self.room.short_label()} · {base} ({self.start:%Y-%m-%d %H:%M} → {self.end:%H:%M})"

    # -------- Helpers de estado / ocupación --------
    @property
    def is_active_now(self) -> bool:
        now = timezone.now()
        return self.start <= now <= self.end and self.status in (ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN)

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    def occupancy_status_at(self, when: timezone.datetime | None = None, soon_threshold_minutes: int = 10) -> str:
        when = when or timezone.now()
        if self.status not in (ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN):
            return OccupancyStatus.FREE
        if self.start <= when <= self.end:
            return OccupancyStatus.BUSY
        soon_delta = timedelta(minutes=max(0, soon_threshold_minutes))
        if self.start - soon_delta <= when < self.start:
            return OccupancyStatus.SOON_BUSY
        return OccupancyStatus.FREE

    # -------- Accesos rápidos a curso/profesor/alumnos --------
    def teacher_display(self) -> str:
        return getattr(self.teacher, "get_full_name", lambda: "")() or getattr(self.teacher, "username", "") or "-"

    def course_display(self) -> str:
        return str(self.course) if self.course_id else "-"

    def course_students(self) -> Sequence:
        if not self.course_id:
            return self.students_snapshot or []
        # Intentamos atributos comunes: .students (M2M) o .enrollments (FK a Student)
        try:
            if hasattr(self.course, "students"):
                return list(self.course.students.all())
            if hasattr(self.course, "enrollments"):
                # si enrollments tiene FK student
                return [e.student for e in self.course.enrollments.select_related("student").all()]
        except Exception:
            pass
        # Fallback: snapshot
        return self.students_snapshot or []
