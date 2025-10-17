from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Permission
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime

from .choices import AccountStatus
from .models import User


# ======================================================
# Acciones masivas
# ======================================================
@admin.action(description="Marcar como Docente")
def mark_teacher(modeladmin, request, queryset):
    updated = queryset.update(is_teacher=True)
    messages.success(request, f"{updated} usuarios marcados como Docente.")


@admin.action(description="Marcar como Apoderado/Tutor")
def mark_guardian(modeladmin, request, queryset):
    updated = queryset.update(is_guardian=True)
    messages.success(request, f"{updated} usuarios marcados como Apoderado.")


@admin.action(description="Marcar como Personal no-docente")
def mark_staff_aux(modeladmin, request, queryset):
    updated = queryset.update(is_staff_aux=True)
    messages.success(request, f"{updated} usuarios marcados como Personal no-docente.")


@admin.action(description="Activar cuentas seleccionadas")
def set_status_active(modeladmin, request, queryset):
    updated = queryset.update(account_status=AccountStatus.ACTIVE, is_active=True)
    messages.success(request, f"{updated} cuentas activadas.")


@admin.action(description="Suspender cuentas seleccionadas")
def set_status_suspended(modeladmin, request, queryset):
    updated = queryset.update(account_status=AccountStatus.SUSPENDED, is_active=False)
    messages.warning(request, f"{updated} cuentas suspendidas.")


@admin.action(description="Exportar CSV detallado")
def export_csv_basic(modeladmin, request, queryset):
    headers = [
        "ID", "Username", "Email", "Nombre", "Apellido", "RUT",
        "Rol", "Área", "Activo", "Estado", "Último acceso", "Creado"
    ]
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)

    for u in queryset.select_related():
        writer.writerow([
            u.id, u.username, u.email, u.first_name, u.last_name,
            u.rut or "-", u.role_display, u.get_staff_area_display(),
            u.is_active, u.get_account_status_display(),
            localtime(u.last_login).isoformat() if u.last_login else "",
            localtime(u.date_joined).isoformat() if u.date_joined else "",
        ])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv")
    resp["Content-Disposition"] = "attachment; filename=usuarios_export.csv"
    return resp


# ======================================================
# Panel Admin
# ======================================================
@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username", "email", "full_name", "rut",
        "role_display_badge", "staff_area_badge", "account_status_badge",
        "is_active", "last_login", "age_display"
    )
    list_filter = (
        "is_active", "is_teacher", "is_guardian", "is_staff_aux",
        "staff_area", "gender", "account_status",
    )
    search_fields = ("username", "email", "first_name", "last_name", "rut")
    ordering = ("username",)
    list_select_related = True
    autocomplete_fields = ["groups", "user_permissions"]

    readonly_fields = ("last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Datos personales", {
            "fields": (
                "first_name", "last_name", "email", "rut", "gender", "marital_status",
                "date_of_birth", "avatar", "bio"
            )
        }),
        ("Preferencias", {"fields": ("language", "timezone", "contact_pref", "phone", "alt_phone")}),
        ("Roles / Segmentación", {
            "fields": ("is_teacher", "is_guardian", "is_staff_aux", "staff_area", "account_status")
        }),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )

    actions = [
        mark_teacher, mark_guardian, mark_staff_aux,
        set_status_active, set_status_suspended,
        export_csv_basic,
    ]

    @admin.display(description="Nombre completo")
    def full_name(self, obj: User) -> str:
        return obj.get_full_name() or "-"

    @admin.display(description="Rol principal")
    def role_display_badge(self, obj: User):
        color = "#007bff" if obj.is_teacher else "#28a745" if obj.is_guardian else "#6c757d"
        return format_html(
            f'<span style="padding:2px 6px;border-radius:4px;background:{color};color:white;">{obj.role_display}</span>'
        )

    @admin.display(description="Área de trabajo")
    def staff_area_badge(self, obj: User):
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:#20c997;color:#fff;">{}</span>',
            obj.get_staff_area_display(),
        )

    @admin.display(description="Estado")
    def account_status_badge(self, obj: User):
        color = {
            AccountStatus.ACTIVE: "#28a745",
            AccountStatus.SUSPENDED: "#ffc107",
            AccountStatus.LOCKED: "#dc3545",
            AccountStatus.DEACTIVATED: "#6c757d",
            AccountStatus.INVITED: "#17a2b8",
        }.get(obj.account_status, "#6c757d")
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
            color, obj.get_account_status_display(),
        )

    @admin.display(description="Edad")
    def age_display(self, obj: User):
        return obj.age or "-"

@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ("name", "codename", "content_type")
    list_filter = ("content_type",)
    search_fields = ("name", "codename", "content_type__app_label")