# apps/asistencia/admin_audit.py
from django.contrib import admin
from django.utils.html import format_html
from django.utils.timezone import localtime

from .models_audit import AuditAction, AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "timestamp_local",
        "user_display",
        "model_name",
        "object_id",
        "action_colored",
        "message_short",
    )
    list_filter = (
        ("timestamp", admin.DateFieldListFilter),
        "model_name",
        "action",
        "user",
    )
    search_fields = ("message", "object_id", "model_name", "user__username")
    readonly_fields = ("timestamp", "user", "model_name", "object_id", "action", "message")
    ordering = ("-timestamp",)

    fieldsets = (
        (None, {
            "fields": ("timestamp", "user", "model_name", "object_id", "action", "message")
        }),
    )

    def timestamp_local(self, obj):
        return localtime(obj.timestamp).strftime("%Y-%m-%d %H:%M:%S")
    timestamp_local.short_description = "Fecha/Hora"

    def user_display(self, obj):
        return obj.user.username if obj.user else "— Sistema —"
    user_display.short_description = "Usuario"

    def action_colored(self, obj):
        colors = {
            AuditAction.CREATED: "#d4edda",   # Verde claro
            AuditAction.UPDATED: "#fff3cd",   # Amarillo
            AuditAction.DELETED: "#f8d7da",   # Rojo claro
        }
        color = colors.get(obj.action, "#e2e3e5")
        return format_html(
            '<span style="background-color:{};padding:3px 6px;border-radius:4px;">{}</span>',
            color,
            obj.get_action_display()
        )
    action_colored.short_description = "Acción"

    def message_short(self, obj):
        return (obj.message[:80] + "…") if len(obj.message) > 80 else obj.message
    message_short.short_description = "Mensaje"
