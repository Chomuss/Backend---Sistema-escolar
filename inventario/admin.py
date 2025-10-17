from __future__ import annotations

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _

from .models import (
    Asset,
    AssetCategory,
    AssetState,
    Attachment,
    AuditEntry,
    AuditSession,
    Consumable,
    Incident,
    Loan,
    LoanItem,
    LoanStatus,
    Location,
    MaintenanceTicket,
    Reservation,
    ReservationItem,
    ReservationStatus,
    StockMovement,
    Supplier,
)


# ============== Utilidades de admin ==============
def _msg(admin_obj, request, text, level=messages.INFO):
    admin_obj.message_user(request, text, level=level)


# ============== Catálogos ==============
@admin.register(AssetCategory)
class AssetCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "track_serial")
    search_fields = ("code", "name")
    list_filter = ("track_serial",)
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "contact", "email", "phone", "warranty_months_default")
    search_fields = ("name", "contact", "email", "phone")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "building", "active")
    list_filter = ("active", "building")
    search_fields = ("name", "building")
    ordering = ("building", "name")
    readonly_fields = ("created_at", "updated_at")


# ============== Inlines ==============
class ReservationItemInline(admin.TabularInline):
    model = ReservationItem
    extra = 0
    autocomplete_fields = ("asset",)


class LoanItemInline(admin.TabularInline):
    model = LoanItem
    extra = 0
    autocomplete_fields = ("asset",)


class AuditEntryInline(admin.TabularInline):
    model = AuditEntry
    extra = 0
    autocomplete_fields = ("asset",)


# ============== Assets ==============
@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = (
        "id", "code", "category", "brand", "model", "state",
        "room", "location", "assigned_to", "assigned_course"
    )
    list_filter = (
        "state", "category", "supplier", "room", "location",
    )
    search_fields = ("code", "serial_number", "brand", "model", "description", "notes")
    ordering = ("code",)
    autocomplete_fields = ("category", "supplier", "room", "location", "assigned_to", "assigned_course")
    readonly_fields = ("created_at", "updated_at")
    actions = ["accion_marcar_mantenimiento", "accion_marcar_disponible", "accion_dar_baja"]

    fieldsets = (
        (_("Identificación"), {
            "fields": ("category", "code", "serial_number", ("brand", "model"), "description")
        }),
        (_("Ubicación / Asignación"), {
            "fields": (("room", "location"), ("assigned_to", "assigned_course"))
        }),
        (_("Compra / Garantía"), {
            "fields": (("supplier", "purchase_cost"), ("purchase_date", "warranty_end"))
        }),
        (_("Estado"), {
            "fields": (("state", "is_active"), "notes")
        }),
        (_("Metadatos"), {
            "classes": ("collapse",),
            "fields": (("created_at", "updated_at"),)
        }),
    )

    @admin.action(description="Marcar en MANTENIMIENTO")
    def accion_marcar_mantenimiento(self, request, queryset: QuerySet[Asset]):
        count = 0
        for a in queryset:
            if a.state != AssetState.BAJA:
                a.state = AssetState.MANTENIMIENTO
                a.save(update_fields=["state", "updated_at"])
                count += 1
        _msg(self, request, f"{count} activo(s) enviado(s) a mantenimiento.", messages.SUCCESS)

    @admin.action(description="Marcar DISPONIBLE")
    def accion_marcar_disponible(self, request, queryset: QuerySet[Asset]):
        n = queryset.exclude(state=AssetState.BAJA).update(state=AssetState.DISPONIBLE)
        _msg(self, request, f"{n} activo(s) marcados como DISPONIBLE.", messages.SUCCESS)

    @admin.action(description="Dar de BAJA")
    def accion_dar_baja(self, request, queryset: QuerySet[Asset]):
        n = queryset.update(state=AssetState.BAJA)
        _msg(self, request, f"{n} activo(s) dados de BAJA.", messages.WARNING)


# ============== Consumibles y Movimientos ==============
@admin.register(Consumable)
class ConsumableAdmin(admin.ModelAdmin):
    list_display = ("id", "sku", "name", "unit", "stock", "min_stock", "below_min_flag")
    list_filter = ("supplier", "location", "room")
    search_fields = ("sku", "name", "notes")
    ordering = ("name",)
    autocomplete_fields = ("supplier", "location", "room")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Bajo mínimo", boolean=True)
    def below_min_flag(self, obj):
        return obj.below_min


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("id", "consumable", "movement_type", "quantity", "user", "created_at", "reason")
    list_filter = ("movement_type", "consumable", "user")
    search_fields = ("reason", "consumable__name", "consumable__sku")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


# ============== Reservas ==============
@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("id", "requested_by", "course", "start", "end", "status")
    list_filter = ("status", "course", "requested_by")
    search_fields = ("notes", "requested_by__username")
    ordering = ("-created_at",)
    autocomplete_fields = ("requested_by", "course")
    inlines = [ReservationItemInline]
    readonly_fields = ("created_at", "updated_at")
    actions = ["accion_aprobar", "accion_rechazar", "accion_cancelar", "accion_vencer", "accion_marcar_cumplida"]

    @admin.action(description="Aprobar reservas seleccionadas")
    def accion_aprobar(self, request, queryset: QuerySet[Reservation]):
        n = queryset.filter(status=ReservationStatus.PENDIENTE).update(status=ReservationStatus.APROBADA)
        _msg(self, request, f"{n} reserva(s) aprobada(s).", messages.SUCCESS)

    @admin.action(description="Rechazar reservas seleccionadas")
    def accion_rechazar(self, request, queryset: QuerySet[Reservation]):
        n = queryset.filter(status=ReservationStatus.PENDIENTE).update(status=ReservationStatus.RECHAZADA)
        _msg(self, request, f"{n} reserva(s) rechazada(s).", messages.WARNING)

    @admin.action(description="Cancelar reservas seleccionadas")
    def accion_cancelar(self, request, queryset: QuerySet[Reservation]):
        n = queryset.filter(status__in=[ReservationStatus.PENDIENTE, ReservationStatus.APROBADA]) \
                    .update(status=ReservationStatus.CANCELADA)
        _msg(self, request, f"{n} reserva(s) cancelada(s).", messages.INFO)

    @admin.action(description="Marcar como VENCIDAS")
    def accion_vencer(self, request, queryset: QuerySet[Reservation]):
        n = queryset.filter(status__in=[ReservationStatus.PENDIENTE, ReservationStatus.APROBADA]) \
                    .update(status=ReservationStatus.VENCIDA)
        _msg(self, request, f"{n} reserva(s) vencida(s).", messages.INFO)

    @admin.action(description="Marcar como CUMPLIDAS")
    def accion_marcar_cumplida(self, request, queryset: QuerySet[Reservation]):
        n = queryset.exclude(status__in=[ReservationStatus.CANCELADA, ReservationStatus.RECHAZADA]) \
                    .update(status=ReservationStatus.CUMPLIDA)
        _msg(self, request, f"{n} reserva(s) marcadas como CUMPLIDA.", messages.SUCCESS)


class LoanItemInlineReadonly(LoanItemInline):
    can_delete = True
    extra = 0


# ============== Préstamos ==============
@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("id", "borrower", "status", "delivered_at", "due_at", "returned_at", "fine_amount")
    list_filter = ("status", "borrower")
    search_fields = ("borrower__username",)
    ordering = ("-created_at",)
    inlines = [LoanItemInlineReadonly]
    autocomplete_fields = ("borrower", "reservation")
    readonly_fields = ("created_at", "updated_at")
    actions = ["accion_marcar_devuelto", "accion_cerrar", "accion_marcar_perdido"]

    @admin.action(description="Marcar como DEVUELTO")
    def accion_marcar_devuelto(self, request, queryset: QuerySet[Loan]):
        n = queryset.exclude(status=LoanStatus.DEVUELTO).update(status=LoanStatus.DEVUELTO, returned_at=None)
        _msg(self, request, f"{n} préstamo(s) marcados como DEVUELTO (ajusta fechas en vista si aplica).", messages.SUCCESS)

    @admin.action(description="Cerrar préstamos (DEVUELTO o PERDIDO)")
    def accion_cerrar(self, request, queryset: QuerySet[Loan]):
        n = queryset.filter(status__in=[LoanStatus.DEVUELTO, LoanStatus.PERDIDO]).update(status=LoanStatus.CERRADO)
        _msg(self, request, f"{n} préstamo(s) cerrados.", messages.INFO)

    @admin.action(description="Marcar como PERDIDO")
    def accion_marcar_perdido(self, request, queryset: QuerySet[Loan]):
        n = queryset.exclude(status=LoanStatus.PERDIDO).update(status=LoanStatus.PERDIDO)
        _msg(self, request, f"{n} préstamo(s) marcados como PERDIDO.", messages.WARNING)


# ============== Mantenimiento ==============
@admin.register(MaintenanceTicket)
class MaintenanceTicketAdmin(admin.ModelAdmin):
    list_display = ("id", "asset", "status", "priority", "opened_by", "assigned_to", "opened_at", "closed_at", "cost")
    list_filter = ("status", "priority", "supplier", "assigned_to")
    search_fields = ("title", "description", "asset__code")
    ordering = ("-created_at",)
    autocomplete_fields = ("asset", "opened_by", "assigned_to", "supplier")
    readonly_fields = ("created_at", "updated_at")


# ============== Incidentes ==============
@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "severity", "status", "asset", "consumable", "reported_by", "occurred_at")
    list_filter = ("severity", "status", "reported_by")
    search_fields = ("title", "description")
    ordering = ("-created_at",)
    autocomplete_fields = ("asset", "consumable", "reported_by", "related_loan")
    readonly_fields = ("created_at", "updated_at")


# ============== Adjuntos ==============
@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "content_type", "object_id", "file", "created_at")
    search_fields = ("title", "notes")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


# ============== Auditorías ==============
@admin.register(AuditSession)
class AuditSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "started_by", "location", "room", "started_at", "closed_at")
    list_filter = ("status", "location", "room")
    search_fields = ("notes", "started_by__username")
    ordering = ("-started_at",)
    autocomplete_fields = ("started_by", "location", "room")
    inlines = [AuditEntryInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "asset", "found", "location_mismatch", "created_at")
    list_filter = ("found", "location_mismatch", "session")
    search_fields = ("asset__code",)
    ordering = ("-created_at",)
    autocomplete_fields = ("session", "asset")
    readonly_fields = ("created_at", "updated_at")
