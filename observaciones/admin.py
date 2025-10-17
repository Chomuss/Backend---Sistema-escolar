# apps/observaciones/admin.py
from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime

from .choices import ObservationStatus
from .models import (
    Action,
    FollowUp,
    Observation,
    ObservationAttachment,
    ObservationTag,
    Referral,
    ShareLog,
)


# =========================
# Catálogo de etiquetas
# =========================
@admin.register(ObservationTag)
class ObservationTagAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("name", "slug")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Inlines
# =========================
class AttachmentInline(admin.TabularInline):
    model = ObservationAttachment
    extra = 0
    fields = ("title", "file", "content_type", "size", "uploaded_by", "created_at")
    readonly_fields = ("content_type", "size", "uploaded_by", "created_at")
    can_delete = True
    show_change_link = True

class FollowUpInline(admin.TabularInline):
    model = FollowUp
    extra = 0
    fields = ("title", "due_at", "status", "responsible", "completed_at", "created_at")
    readonly_fields = ("created_at", "completed_at")
    show_change_link = True

class ActionInline(admin.TabularInline):
    model = Action
    extra = 0
    fields = ("type", "description", "responsible", "due_at", "compliance", "fulfilled_at", "created_at")
    readonly_fields = ("created_at", "fulfilled_at")
    show_change_link = True

class ReferralInline(admin.TabularInline):
    model = Referral
    extra = 0
    fields = ("type", "notes", "target_ct", "target_id", "created_at")
    readonly_fields = ("created_at",)
    show_change_link = True

class ShareLogInline(admin.TabularInline):
    model = ShareLog
    extra = 0
    fields = ("actor", "audience", "reason", "notes", "shared_at")
    readonly_fields = ("actor", "audience", "reason", "notes", "shared_at")
    can_delete = False


# =========================
# Acciones masivas (Observación)
# =========================
@admin.action(description="Cerrar observaciones seleccionadas")
def close_selected(modeladmin, request, queryset):
    # Evita cerrar dos veces
    updated = queryset.exclude(status=ObservationStatus.CERRADA).update(status=ObservationStatus.CERRADA)
    modeladmin.message_user(request, f"Se cerraron {updated} observaciones.")

@admin.action(description="Marcar como compartidas con apoderados (sin validar consentimiento)")
def mark_shared(modeladmin, request, queryset):
    # Nota: no valida consentimiento (acción administrativa). Úsala con criterio.
    updated = queryset.update(shared_with_guardians=True)
    modeladmin.message_user(request, f"Se marcaron {updated} observaciones como 'compartidas'.")

@admin.action(description="Exportar CSV (seguro: sin texto sensible)")
def export_csv_safe(modeladmin, request, queryset):
    """
    Exportación ligera sin campos sensibles (omite 'summary' completo y 'details').
    Incluye IDs para cruzar datos si se requiere.
    """
    headers = [
        "id", "student_id", "student", "course_id", "course",
        "author", "type", "severity", "status",
        "title", "occurred_at", "sensitive", "visibility_scope",
        "shared_with_guardians", "last_shared_at", "created_at"
    ]
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)

    for obj in queryset.select_related("student", "course", "author"):
        row = [
            obj.id,
            getattr(obj.student, "id", None),
            str(obj.student),
            getattr(obj.course, "id", None),
            str(obj.course) if obj.course_id else "",
            getattr(obj.author, "username", "") if obj.author_id else "",
            obj.get_type_display(),
            obj.get_severity_display(),
            obj.get_status_display(),
            obj.title,
            localtime(obj.occurred_at).isoformat() if obj.occurred_at else "",
            "Sí" if obj.sensitive else "No",
            obj.get_visibility_scope_display(),
            "Sí" if obj.shared_with_guardians else "No",
            localtime(obj.last_shared_at).isoformat() if obj.last_shared_at else "",
            localtime(obj.created_at).isoformat() if obj.created_at else "",
        ]
        writer.writerow(row)

    resp = HttpResponse(buffer.getvalue(), content_type="text/csv")
    resp["Content-Disposition"] = "attachment; filename=observaciones.csv"
    return resp


# =========================
# Admin principal (Observación)
# =========================
@admin.register(Observation)
class ObservationAdmin(admin.ModelAdmin):
    # Listado
    list_display = (
        "id", "student_short", "course_short", "title",
        "type", "severity", "status",
        "sensitive_badge", "scope_badge",
        "occurred_at", "created_at",
    )
    list_filter = (
        "type", "severity", "status", "sensitive", "visibility_scope",
        "created_at", "occurred_at", "shared_with_guardians",
        "tags",
    )
    search_fields = ("title", "summary", "author__username", "student__first_name", "student__last_name")
    date_hierarchy = "occurred_at"
    ordering = ("-occurred_at", "-id")

    # Edición
    readonly_fields = ("created_at", "updated_at", "last_shared_at")
    filter_horizontal = ("tags",)
    fieldsets = (
        ("Alumno y curso", {
            "fields": ("student", "course")
        }),
        ("Autores", {
            "fields": ("author", "coauthor")
        }),
        ("Clasificación", {
            "fields": ("type", "severity", "status")
        }),
        ("Contenido", {
            "fields": ("title", "summary", "occurred_at", "details", "referred_to")
        }),
        ("Privacidad y compartición", {
            "fields": ("sensitive", "visibility_scope", "consent_status", "consent_record",
                       "shared_with_guardians", "last_shared_at")
        }),
        ("Etiquetas", {
            "fields": ("tags",)
        }),
        ("Metadatos", {
            "classes": ("collapse",),
            "fields": ("created_at", "updated_at")
        }),
    )

    inlines = [FollowUpInline, ActionInline, AttachmentInline, ReferralInline, ShareLogInline]
    actions = [close_selected, mark_shared, export_csv_safe]

    # ------ helpers visuales ------
    @admin.display(description="Alumno", ordering="student")
    def student_short(self, obj):
        return str(obj.student)

    @admin.display(description="Curso", ordering="course")
    def course_short(self, obj):
        return str(obj.course) if obj.course_id else "-"

    @admin.display(description="Sensible")
    def sensitive_badge(self, obj):
        color = "#d9534f" if obj.sensitive else "#5cb85c"
        label = "Sí" if obj.sensitive else "No"
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>', color, label)

    @admin.display(description="Visibilidad")
    def scope_badge(self, obj):
        label = obj.get_visibility_scope_display()
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:#428bca;color:#fff;">{}</span>', label)


# =========================
# Admins secundarios
# =========================
@admin.register(ObservationAttachment)
class ObservationAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "title", "content_type", "size", "uploaded_by", "created_at")
    search_fields = ("title", "file", "uploaded_by__username")
    list_filter = ("content_type", "created_at")
    ordering = ("-created_at",)
    readonly_fields = ("content_type", "size", "uploaded_by", "created_at", "updated_at")

@admin.register(FollowUp)
class FollowUpAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "title", "due_at", "status", "responsible", "completed_at", "created_at")
    list_filter = ("status", "due_at", "created_at")
    search_fields = ("title", "notes", "responsible__username")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "completed_at")

@admin.register(Action)
class ActionAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "type", "responsible", "due_at", "compliance", "fulfilled_at", "created_at")
    list_filter = ("type", "compliance", "due_at", "created_at")
    search_fields = ("description", "responsible__username")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "fulfilled_at")

@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "type", "target_ct", "target_id", "created_at")
    list_filter = ("type", "created_at")
    search_fields = ("notes",)
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")

@admin.register(ShareLog)
class ShareLogAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "actor", "audience", "shared_at")
    list_filter = ("audience", "shared_at")
    search_fields = ("reason", "notes", "actor__username")
    ordering = ("-shared_at",)
    readonly_fields = ("created_at", "updated_at")
