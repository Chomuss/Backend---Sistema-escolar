from __future__ import annotations

from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .choices import RoomState
from .models import (
    Building,
    Room,
    RoomClosure,
    RoomEquipment,
    RoomFeature,
    RoomPhoto,
    RoomReservation,
)
from .services.export import export_reservations_csv
from .services.reservations import (
    approve_reservation,
    cancel_reservation,
    reject_reservation,
)


# =========================
# Inlines
# =========================
class RoomEquipmentInline(admin.TabularInline):
    model = RoomEquipment
    extra = 0
    fields = ("kind", "label", "quantity", "is_fixed", "serial_number", "notes")
    classes = ("collapse",)

class RoomPhotoInline(admin.TabularInline):
    model = RoomPhoto
    extra = 0
    fields = ("image", "title", "uploaded_by")
    readonly_fields = ("uploaded_by",)
    classes = ("collapse",)


# =========================
# Catálogos
# =========================
@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "address", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("code", "name", "address")
    ordering = ("code",)

@admin.register(RoomFeature)
class RoomFeatureAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "active")
    list_filter = ("active",)
    search_fields = ("name", "slug")
    ordering = ("name",)


# =========================
# Room
# =========================
@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = (
        "building", "code", "name", "type_badge", "state_badge",
        "capacity", "access_badge", "is_active",
    )
    list_filter = (
        "building", "type", "state", "access_policy", "is_active", "features",
    )
    search_fields = ("code", "name", "building__code", "building__name", "notes")
    ordering = ("building__code", "code")
    inlines = (RoomEquipmentInline, RoomPhotoInline)
    filter_horizontal = ("features", "managers")
    readonly_fields = ("created_at", "updated_at")
    fields = (
        "building", ("code", "name"), ("type", "state"),
        ("floor", "capacity", "seating_layout", "wheelchair_access"),
        ("access_policy", "is_active"),
        "features", "managers", "notes",
        ("created_at", "updated_at"),
    )

    def type_badge(self, obj):
        return format_html('<span style="padding:2px 6px;border-radius:6px;background:#eef;">{}</span>', obj.get_type_display())
    type_badge.short_description = "Tipo"

    def state_badge(self, obj):
        color = {"OPR": "#e6ffed", "MTN": "#fff3cd", "OOS": "#fdecea", "INA": "#eeeeee"}.get(obj.state, "#eee")
        return format_html('<span style="padding:2px 6px;border-radius:6px;background:{};">{}</span>', color, obj.get_state_display())
    state_badge.short_description = "Estado"

    def access_badge(self, obj):
        return format_html('<code style="background:#f6f8fa;padding:2px 4px;border-radius:4px;">{}</code>', obj.get_access_policy_display())
    access_badge.short_description = "Acceso"

    # Acciones masivas
    @admin.action(description="Marcar salas como operativas")
    def action_set_operational(self, request, queryset):
        updated = queryset.update(state=RoomState.OPERATIONAL)
        self.message_user(request, _(f"{updated} sala(s) marcadas como operativas."), level=messages.SUCCESS)

    @admin.action(description="Marcar salas en mantención")
    def action_set_maintenance(self, request, queryset):
        updated = queryset.update(state=RoomState.MAINTENANCE)
        self.message_user(request, _(f"{updated} sala(s) marcadas en mantención."), level=messages.INFO)

    @admin.action(description="Marcar salas fuera de servicio")
    def action_set_oos(self, request, queryset):
        updated = queryset.update(state=RoomState.OUT_OF_SERVICE)
        self.message_user(request, _(f"{updated} sala(s) fuera de servicio."), level=messages.WARNING)

    @admin.action(description="Activar salas")
    def action_activate(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, _(f"{updated} sala(s) activadas."), level=messages.SUCCESS)

    @admin.action(description="Desactivar salas")
    def action_deactivate(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, _(f"{updated} sala(s) desactivadas."), level=messages.WARNING)

    actions = [
        "action_set_operational",
        "action_set_maintenance",
        "action_set_oos",
        "action_activate",
        "action_deactivate",
    ]


# =========================
# RoomClosure
# =========================
@admin.register(RoomClosure)
class RoomClosureAdmin(admin.ModelAdmin):
    list_display = ("room", "title", "reason", "start", "end", "created_by")
    list_filter = ("reason", "room__building")
    search_fields = ("title", "description", "room__code", "room__name")
    ordering = ("-start",)
    readonly_fields = ("created_at", "updated_at")
    fields = ("room", "reason", "title", "description", ("start", "end"), "created_by", ("created_at", "updated_at"))


# =========================
# RoomReservation
# =========================
@admin.register(RoomReservation)
class RoomReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "room", "building_code", "start", "end",
        "status_badge", "purpose", "title", "teacher", "course", "requested_by",
    )
    list_filter = (
        "status", "purpose", "room__building",
    )
    search_fields = (
        "title", "description", "room__code", "room__name",
        "room__building__code", "room__building__name",
    )
    date_hierarchy = "start"
    ordering = ("-start",)
    readonly_fields = ("created_at", "updated_at", "approved_at", "checkin_at", "checkout_at")
    fields = (
        "room", ("course", "teacher"), ("requested_by", "purpose", "source"),
        "title", "description", ("start", "end"),
        ("status", "approved_by", "approved_at"),
        ("expected_attendance",),
        "requested_features",
        ("checkin_at", "checkout_at"),
        ("created_at", "updated_at"),
        "students_snapshot",
    )
    filter_horizontal = ("requested_features",)

    def building_code(self, obj):
        return obj.room.building.code
    building_code.short_description = "Edificio"

    def status_badge(self, obj):
        colors = {
            "APR": "#e6ffed", "PND": "#fff3cd", "REJ": "#fdecea",
            "CXL": "#f2f2f2", "CHK": "#e0f7fa", "CMP": "#e8eaf6", "DRF": "#f6f8fa", "NSH": "#ffe0e0"
        }
        return format_html('<span style="padding:2px 6px;border-radius:6px;background:{};">{}</span>',
                           colors.get(obj.status, "#eee"), obj.get_status_display())
    status_badge.short_description = "Estado"

    # -------- Acciones masivas --------
    @admin.action(description="Aprobar reservas seleccionadas")
    def action_approve(self, request, queryset):
        ok, fail = 0, 0
        with transaction.atomic():
            for res in queryset.select_related("room"):
                try:
                    approve_reservation(approver=request.user, reservation=res)
                    ok += 1
                except Exception:
                    fail += 1
        if ok:
            self.message_user(request, _(f"{ok} reserva(s) aprobadas."), level=messages.SUCCESS)
        if fail:
            self.message_user(request, _(f"{fail} reserva(s) no pudieron aprobarse."), level=messages.WARNING)

    @admin.action(description="Rechazar reservas seleccionadas")
    def action_reject(self, request, queryset):
        ok, fail = 0, 0
        with transaction.atomic():
            for res in queryset.select_related("room"):
                try:
                    reject_reservation(approver=request.user, reservation=res, reason="(admin)")
                    ok += 1
                except Exception:
                    fail += 1
        if ok:
            self.message_user(request, _(f"{ok} reserva(s) rechazadas."), level=messages.INFO)
        if fail:
            self.message_user(request, _(f"{fail} reserva(s) no pudieron rechazarse."), level=messages.WARNING)

    @admin.action(description="Cancelar reservas seleccionadas")
    def action_cancel(self, request, queryset):
        ok, fail = 0, 0
        with transaction.atomic():
            for res in queryset.select_related("room"):
                try:
                    cancel_reservation(actor=request.user, reservation=res, reason="(admin)")
                    ok += 1
                except Exception:
                    fail += 1
        if ok:
            self.message_user(request, _(f"{ok} reserva(s) canceladas."), level=messages.WARNING)
        if fail:
            self.message_user(request, _(f"{fail} reserva(s) no pudieron cancelarse."), level=messages.ERROR)

    @admin.action(description="Exportar reservas seleccionadas a CSV")
    def action_export_csv(self, request, queryset):
        csv_text = export_reservations_csv(queryset)
        resp = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="reservas_seleccionadas.csv"'
        return resp

    actions = ["action_approve", "action_reject", "action_cancel", "action_export_csv"]
