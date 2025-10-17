# apps/inventario/models.py
from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


# ======================================================
# Helpers base
# ======================================================
def get_room_model_label() -> str:
    """Permite referenciar salas si existe app de salas."""
    return getattr(settings, "ROOM_MODEL", "salas.Room")

def now_dt():
    return timezone.now()

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)
    class Meta:
        abstract = True


# ======================================================
# Modulos enumerados
# ======================================================
class AssetState(models.TextChoices):
    DISPONIBLE = "AVL", "Disponible"
    RESERVADO  = "RSV", "Reservado"
    PRESTADO   = "LND", "Prestado"
    MANTENIMIENTO = "MTN", "En mantenimiento"
    BAJA       = "RET", "Dado de baja"

class ReservationStatus(models.TextChoices):
    PENDIENTE = "PEN", "Pendiente"
    APROBADA  = "APR", "Aprobada"
    RECHAZADA = "REJ", "Rechazada"
    CANCELADA = "CAN", "Cancelada"
    VENCIDA   = "EXP", "Vencida"
    CUMPLIDA  = "FUL", "Cumplida"

class LoanStatus(models.TextChoices):
    ABIERTO   = "OPN", "Abierto"
    DEVUELTO  = "RET", "Devuelto"
    VENCIDO   = "LATE", "Vencido"
    PERDIDO   = "LOST", "Perdido"
    CERRADO   = "CLO", "Cerrado"

class MaintenanceStatus(models.TextChoices):
    ABIERTO  = "OPN", "Abierto"
    PROCESO  = "WIP", "En proceso"
    ESPERA   = "HLD", "En espera"
    CERRADO  = "CLO", "Cerrado"

class Priority(models.IntegerChoices):
    BAJA = 1, "Baja"
    MEDIA = 2, "Media"
    ALTA = 3, "Alta"
    CRITICA = 4, "Crítica"

class IncidentSeverity(models.TextChoices):
    BAJA = "LOW", "Baja"
    MEDIA = "MED", "Media"
    ALTA = "HIG", "Alta"
    CRITICA = "CRT", "Crítica"

class MovementType(models.TextChoices):
    ENTRADA = "IN", "Entrada"
    SALIDA  = "OUT", "Salida"
    AJUSTE  = "ADJ", "Ajuste"


# ======================================================
# Catálogos y maestros
# ======================================================
class AssetCategory(TimeStampedModel):
    code = models.CharField("Código", max_length=20, unique=True)
    name = models.CharField("Nombre", max_length=80, unique=True)
    description = models.CharField("Descripción", max_length=240, blank=True, default="")
    track_serial = models.BooleanField("Rastrear por N° de serie", default=True)

    class Meta:
        verbose_name = "Categoría de Activo"
        verbose_name_plural = "Categorías de Activos"
        ordering = ("name",)
        db_table = "inv_asset_category"

    def __str__(self):
        return f"{self.name} ({self.code})"


class Supplier(TimeStampedModel):
    name = models.CharField("Proveedor", max_length=120, unique=True)
    contact = models.CharField("Contacto", max_length=120, blank=True, default="")
    email = models.EmailField("Email", blank=True, null=True)
    phone = models.CharField("Teléfono", max_length=30, blank=True, default="")
    warranty_months_default = models.PositiveIntegerField("Garantía (meses, por defecto)", default=12)

    class Meta:
        verbose_name = "Proveedor"
        verbose_name_plural = "Proveedores"
        ordering = ("name",)
        db_table = "inv_supplier"

    def __str__(self):
        return self.name


class Location(TimeStampedModel):
    name = models.CharField("Nombre", max_length=80, unique=True)
    building = models.CharField("Edificio", max_length=80, blank=True, default="")
    notes = models.CharField("Notas", max_length=240, blank=True, default="")
    active = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Ubicación"
        verbose_name_plural = "Ubicaciones"
        ordering = ("building", "name")
        db_table = "inv_location"

    def __str__(self):
        b = f"{self.building} · " if self.building else ""
        return f"{b}{self.name}"


# ======================================================
# Activos y consumibles
# ======================================================
class Asset(TimeStampedModel):
    category = models.ForeignKey(AssetCategory, on_delete=models.PROTECT, related_name="assets", verbose_name="Categoría")
    code = models.CharField("Código interno", max_length=40, unique=True,
                            help_text="Etiqueta/Patente interna (única).")
    serial_number = models.CharField("N° de serie", max_length=80, blank=True, null=True, unique=True)
    brand = models.CharField("Marca", max_length=80, blank=True, default="")
    model = models.CharField("Modelo", max_length=80, blank=True, default="")
    description = models.CharField("Descripción", max_length=240, blank=True, default="")
    room = models.ForeignKey(get_room_model_label(), on_delete=models.SET_NULL,
                             null=True, blank=True, related_name="assets", verbose_name="Sala")
    location = models.ForeignKey(Location, on_delete=models.SET_NULL,
                                 null=True, blank=True, related_name="assets", verbose_name="Ubicación (bodega)")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name="assigned_assets", verbose_name="Asignado a")
    assigned_course = models.ForeignKey("academico.Course", on_delete=models.SET_NULL,
                                        null=True, blank=True, related_name="assets", verbose_name="Curso asignado")
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name="assets")
    purchase_date = models.DateField("Fecha compra", null=True, blank=True)
    warranty_end = models.DateField("Fin garantía", null=True, blank=True)
    purchase_cost = models.DecimalField("Costo", max_digits=12, decimal_places=2,
                                        validators=[MinValueValidator(Decimal("0.00"))], default=Decimal("0.00"))
    state = models.CharField("Estado", max_length=3, choices=AssetState.choices, default=AssetState.DISPONIBLE)
    is_active = models.BooleanField("Activo en sistema", default=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Activo"
        verbose_name_plural = "Activos"
        ordering = ("code",)
        db_table = "inv_asset"
        constraints = [
            models.CheckConstraint(check=~models.Q(code=""), name="ck_asset_code_not_empty"),
        ]
        indexes = [
            models.Index(fields=["state"], name="ix_asset_state"),
            models.Index(fields=["category", "state"], name="ix_asset_cat_state"),
            models.Index(fields=["room"], name="ix_asset_room"),
            models.Index(fields=["location"], name="ix_asset_location"),
        ]

    def clean(self):
        if self.serial_number and self.category.track_serial:
            clash = Asset.objects.filter(serial_number=self.serial_number).exclude(pk=self.pk).exists()
            if clash:
                raise ValidationError("El N° de serie ya existe en otro activo.")
        if self.room_id and self.location_id:
            raise ValidationError("Use sala o ubicación (bodega), no ambas.")

        if self.warranty_end and self.purchase_date and self.warranty_end < self.purchase_date:
            raise ValidationError("La garantía no puede finalizar antes de la compra.")

    # --------- Transiciones de estado  ---------
    def mark_maintenance(self, note: str = ""):
        if self.state == AssetState.BAJA:
            raise ValidationError("Un activo dado de baja no puede ir a mantenimiento.")
        self.state = AssetState.MANTENIMIENTO
        if note:
            self.notes = (self.notes + " · " + note).strip()
        self.save(update_fields=["state", "notes", "updated_at"])

    def mark_available(self, note: str = ""):
        if self.state == AssetState.BAJA:
            raise ValidationError("Activo dado de baja no puede ser disponible.")
        self.state = AssetState.DISPONIBLE
        if note:
            self.notes = (self.notes + " · " + note).strip()
        self.save(update_fields=["state", "notes", "updated_at"])

    def retire(self, reason: str = ""):
        self.state = AssetState.BAJA
        if reason:
            self.notes = (self.notes + " · Baja: " + reason).strip()
        self.save(update_fields=["state", "notes", "updated_at"])

    def __str__(self):
        return f"{self.code} · {self.brand} {self.model}".strip(" ·")


class Consumable(TimeStampedModel):
    sku = models.CharField("SKU", max_length=40, unique=True)
    name = models.CharField("Nombre", max_length=120)
    unit = models.CharField("Unidad", max_length=20, default="un")
    stock = models.IntegerField("Stock", default=0)
    min_stock = models.IntegerField("Stock mínimo", default=0)
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name="consumables")
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="consumables")
    room = models.ForeignKey(get_room_model_label(), on_delete=models.SET_NULL, null=True, blank=True, related_name="consumables")
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Consumible"
        verbose_name_plural = "Consumibles"
        ordering = ("name",)
        db_table = "inv_consumable"
        indexes = [
            models.Index(fields=["name"], name="ix_cons_name"),
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    @property
    def below_min(self) -> bool:
        return self.stock <= self.min_stock


class StockMovement(TimeStampedModel):
    consumable = models.ForeignKey(Consumable, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField("Tipo", max_length=3, choices=MovementType.choices)
    quantity = models.IntegerField("Cantidad", validators=[MinValueValidator(1)])
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.CharField("Motivo", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Movimiento de Stock"
        verbose_name_plural = "Movimientos de Stock"
        ordering = ("-created_at",)
        db_table = "inv_stock_movement"
        indexes = [
            models.Index(fields=["consumable", "created_at"], name="ix_stk_cons_date"),
        ]

    def clean(self):
        if self.movement_type not in MovementType.values:
            raise ValidationError("Tipo de movimiento inválido.")

    def apply(self):
        cons = self.consumable
        if self.movement_type == MovementType.ENTRADA:
            cons.stock += self.quantity
        elif self.movement_type == MovementType.SALIDA:
            if cons.stock - self.quantity < 0:
                raise ValidationError("Stock insuficiente.")
            cons.stock -= self.quantity
        else:
            cons.stock += self.quantity if self.quantity else 0
        cons.save(update_fields=["stock", "updated_at"])


# ======================================================
# Reservas y préstamos
# ======================================================
class Reservation(TimeStampedModel):
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations", verbose_name="Solicitante")
    course = models.ForeignKey("academico.Course", on_delete=models.SET_NULL, null=True, blank=True, related_name="reservations", verbose_name="Curso (opcional)")
    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Fin")
    status = models.CharField("Estado", max_length=3, choices=ReservationStatus.choices, default=ReservationStatus.PENDIENTE)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        db_table = "inv_reservation"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(check=models.Q(end__gt=models.F("start")), name="ck_resv_time_pos"),
        ]
        indexes = [
            models.Index(fields=["status"], name="ix_resv_status"),
            models.Index(fields=["start", "end"], name="ix_resv_range"),
        ]

    def clean(self):
        if self.end and self.start and self.end <= self.start:
            raise ValidationError("La fecha/hora de fin debe ser posterior al inicio.")

    def __str__(self):
        return f"Reserva #{self.id} {self.start}→{self.end} ({self.get_status_display()})"


class ReservationItem(models.Model):
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name="items")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="reservation_items")

    class Meta:
        verbose_name = "Ítem de Reserva"
        verbose_name_plural = "Ítems de Reserva"
        db_table = "inv_reservation_item"
        unique_together = (("reservation", "asset"),)
        indexes = [
            models.Index(fields=["asset"], name="ix_resvitem_asset"),
        ]

    def __str__(self):
        return f"Resv {self.reservation_id} · {self.asset_id}"


class Loan(TimeStampedModel):
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True, related_name="loans")
    borrower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loans", verbose_name="Beneficiario")
    delivered_at = models.DateTimeField("Entregado en", null=True, blank=True)
    due_at = models.DateTimeField("Fecha compromiso devolución", null=True, blank=True)
    returned_at = models.DateTimeField("Devuelto en", null=True, blank=True)
    status = models.CharField("Estado", max_length=4, choices=LoanStatus.choices, default=LoanStatus.ABIERTO)
    condition_notes = models.CharField("Condición/Observaciones", max_length=240, blank=True, default="")
    fine_amount = models.DecimalField("Multa", max_digits=10, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        verbose_name = "Préstamo"
        verbose_name_plural = "Préstamos"
        db_table = "inv_loan"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status"], name="ix_loan_status"),
            models.Index(fields=["borrower", "status"], name="ix_loan_borrower_status"),
        ]

    def __str__(self):
        return f"Préstamo #{self.id} ({self.get_status_display()})"


class LoanItem(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="items")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="loan_items")
    condition_out = models.CharField("Condición (salida)", max_length=120, blank=True, default="")
    condition_in = models.CharField("Condición (devolución)", max_length=120, blank=True, default="")

    class Meta:
        verbose_name = "Ítem de Préstamo"
        verbose_name_plural = "Ítems de Préstamo"
        db_table = "inv_loan_item"
        unique_together = (("loan", "asset"),)
        indexes = [
            models.Index(fields=["asset"], name="ix_loanitem_asset"),
        ]

    def __str__(self):
        return f"Loan {self.loan_id} · {self.asset_id}"


# ======================================================
# Mantenimiento e incidentes
# ======================================================
class MaintenanceTicket(TimeStampedModel):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="maintenance")
    title = models.CharField("Título", max_length=120)
    description = models.TextField("Descripción", blank=True, default="")
    status = models.CharField("Estado", max_length=3, choices=MaintenanceStatus.choices, default=MaintenanceStatus.ABIERTO)
    priority = models.IntegerField("Prioridad", choices=Priority.choices, default=Priority.MEDIA)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets_opened")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets_assigned")
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True)
    opened_at = models.DateTimeField("Abierto en", default=now_dt)
    closed_at = models.DateTimeField("Cerrado en", null=True, blank=True)
    cost = models.DecimalField("Costo", max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        verbose_name = "Ticket de Mantenimiento"
        verbose_name_plural = "Tickets de Mantenimiento"
        db_table = "inv_maintenance"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "priority"], name="ix_mnt_status_prio"),
        ]

    def __str__(self):
        return f"MTN #{self.id} · {self.asset.code} · {self.get_status_display()}"


class Incident(TimeStampedModel):
    asset = models.ForeignKey(Asset, on_delete=models.SET_NULL, null=True, blank=True, related_name="incidents")
    consumable = models.ForeignKey(Consumable, on_delete=models.SET_NULL, null=True, blank=True, related_name="incidents")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="incidents_reported")
    related_loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="incidents")
    severity = models.CharField("Severidad", max_length=3, choices=IncidentSeverity.choices, default=IncidentSeverity.MEDIA)
    status = models.CharField("Estado", max_length=4, default="OPN", choices=[("OPN","Abierto"),("CLO","Cerrado")])
    title = models.CharField("Título", max_length=120)
    description = models.TextField("Descripción", blank=True, default="")
    occurred_at = models.DateTimeField("Ocurrió en", null=True, blank=True)

    class Meta:
        verbose_name = "Incidente"
        verbose_name_plural = "Incidentes"
        db_table = "inv_incident"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["severity", "status"], name="ix_inc_sev_status"),
        ]

    def __str__(self):
        return f"INC #{self.id} · {self.get_severity_display()} · {self.get_status_display()}"


# ======================================================
# Adjuntos genéricos (fotos, boletas, informes)
# ======================================================
class Attachment(TimeStampedModel):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")
    file = models.FileField(upload_to="inventario/attachments/%Y/%m/", null=False, blank=False)
    title = models.CharField("Título", max_length=120, blank=True, default="")
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Adjunto"
        verbose_name_plural = "Adjuntos"
        db_table = "inv_attachment"
        ordering = ("-created_at",)

    def __str__(self):
        return self.title or self.file.name


# ======================================================
# Auditorías físicas
# ======================================================
class AuditStatus(models.TextChoices):
    ABIERTA = "OPN", "Abierta"
    CERRADA = "CLO", "Cerrada"

class AuditSession(TimeStampedModel):
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="audits", null=True, blank=True)
    room = models.ForeignKey(get_room_model_label(), on_delete=models.PROTECT, related_name="audits", null=True, blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="audits_started")
    status = models.CharField("Estado", max_length=3, choices=AuditStatus.choices, default=AuditStatus.ABIERTA)
    started_at = models.DateTimeField("Iniciada en", default=now_dt)
    closed_at = models.DateTimeField("Cerrada en", null=True, blank=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Auditoría"
        verbose_name_plural = "Auditorías"
        db_table = "inv_audit_session"
        ordering = ("-started_at",)
        constraints = [
            models.CheckConstraint(
                check=~(models.Q(location__isnull=False) & models.Q(room__isnull=False)),
                name="ck_audit_loc_xor_room"
            )
        ]

    def __str__(self):
        scope = self.location or self.room or "General"
        return f"AUD #{self.id} · {scope} · {self.get_status_display()}"


class AuditEntry(TimeStampedModel):
    session = models.ForeignKey(AuditSession, on_delete=models.CASCADE, related_name="entries")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="audit_entries")
    found = models.BooleanField("Encontrado", default=True)
    location_mismatch = models.BooleanField("Ubicación distinta", default=False)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Resultado de Auditoría"
        verbose_name_plural = "Resultados de Auditoría"
        db_table = "inv_audit_entry"
        unique_together = (("session", "asset"),)
        indexes = [
            models.Index(fields=["found", "location_mismatch"], name="ix_aud_found_loc"),
        ]

    def __str__(self):
        return f"AUD {self.session_id} · {self.asset.code} · {'OK' if self.found else 'No encontrado'}"
