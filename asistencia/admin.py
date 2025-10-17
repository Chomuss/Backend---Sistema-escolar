import csv
import io

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.encoding import smart_str
from django.utils.html import format_html
from django.utils.timezone import localtime
from openpyxl import Workbook

# Importaciones de módulos internos
from .models import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    JustificationStatus,
)
from .models_audit import AuditAction, AuditLog
from .models_summary import AttendanceSummary


# ======================================================
# AUDITORÍA
# ======================================================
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
    list_filter = (("timestamp", admin.DateFieldListFilter), "model_name", "action", "user")
    search_fields = ("message", "object_id", "model_name", "user__username")
    readonly_fields = ("timestamp", "user", "model_name", "object_id", "action", "message")
    ordering = ("-timestamp",)

    def timestamp_local(self, obj):
        return localtime(obj.timestamp).strftime("%Y-%m-%d %H:%M:%S")
    timestamp_local.short_description = "Fecha/Hora"

    def user_display(self, obj):
        return obj.user.username if obj.user else "— Sistema —"
    user_display.short_description = "Usuario"

    def action_colored(self, obj):
        colors = {
            AuditAction.CREATED: "#d4edda",
            AuditAction.UPDATED: "#fff3cd",
            AuditAction.DELETED: "#f8d7da",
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


# ======================================================
# INLINES
# ======================================================
class AttendanceRecordInline(admin.TabularInline):
    model = AttendanceRecord
    extra = 0
    fields = ("student", "status", "minutes_late", "justification", "notes", "created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)

    def has_change_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)

    def has_delete_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)


# ======================================================
# MIXINS
# ======================================================
class AuditSaveMixin:
    """Rellena created_by / updated_by automáticamente."""
    def save_model(self, request, obj, form, change):
        if not obj.pk and hasattr(obj, "created_by"):
            obj.created_by = request.user
        if hasattr(obj, "updated_by"):
            obj.updated_by = request.user
        super().save_model(request, obj, form, change)


class AttendanceExportMixin:
    """Mixin reutilizable para exportar asistencia."""
    def _build_queryset(self, request, queryset):
        if request.user.is_superuser:
            return queryset
        if hasattr(self.model, "course_subject"):
            return queryset.filter(course_subject__teacher=request.user)
        return queryset.filter(session__course_subject__teacher=request.user)

    @admin.action(description="Exportar como CSV")
    def export_as_csv(self, request, queryset):
        qs = self._build_queryset(request, queryset)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow([
            "Fecha", "Curso", "Asignatura", "Estudiante",
            "Estado", "Minutos de atraso", "Docente", "Cerrada", "Actualizado en"
        ])

        records = (
            AttendanceRecord.objects.filter(session__in=qs)
            if self.model.__name__ == "AttendanceSession"
            else qs
        ).select_related(
            "session__course_subject__course", "session__course_subject__subject",
            "student", "session__taken_by"
        )

        for rec in records:
            s = rec.session
            writer.writerow([
                s.date, s.course_subject.course, s.course_subject.subject,
                rec.student, rec.get_status_display(), rec.minutes_late,
                s.taken_by or "—", "Sí" if s.is_closed else "No",
                localtime(rec.updated_at).strftime("%Y-%m-%d %H:%M")
            ])
        response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="asistencia_{timezone.now():%Y%m%d_%H%M}.csv"'
        return response

    @admin.action(description="Exportar como Excel (XLSX)")
    def export_as_excel(self, request, queryset):
        qs = self._build_queryset(request, queryset)
        wb = Workbook()
        ws = wb.active
        ws.title = "Asistencia"
        headers = ["Fecha", "Curso", "Asignatura", "Estudiante", "Estado", "Minutos de atraso", "Docente", "Cerrada", "Actualizado en"]
        ws.append(headers)

        records = (
            AttendanceRecord.objects.filter(session__in=qs)
            if self.model.__name__ == "AttendanceSession"
            else qs
        ).select_related(
            "session__course_subject__course", "session__course_subject__subject",
            "student", "session__taken_by"
        )

        for rec in records:
            s = rec.session
            ws.append([
                s.date, str(s.course_subject.course), str(s.course_subject.subject),
                str(rec.student), rec.get_status_display(), rec.minutes_late,
                str(s.taken_by or "—"), "Sí" if s.is_closed else "No",
                localtime(rec.updated_at).strftime("%Y-%m-%d %H:%M")
            ])
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        response = HttpResponse(output, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="asistencia_{timezone.now():%Y%m%d_%H%M}.xlsx"'
        return response


# ======================================================
# ADMIN PRINCIPALES
# ======================================================
@admin.register(AttendanceSession)
class AttendanceSessionAdmin(AttendanceExportMixin, AuditSaveMixin, admin.ModelAdmin):
    list_display = ("id", "period", "course_subject", "date", "ref", "planned_students", "taken_by", "is_closed", "closed_at")
    list_filter = ("is_closed", "period", ("date", admin.DateFieldListFilter))
    search_fields = ("notes", "block_code", "course_subject__subject__name")
    readonly_fields = ("closed_at", "created_at", "updated_at")
    inlines = [AttendanceRecordInline]
    actions = ["accion_cerrar_sesiones", "export_as_csv", "export_as_excel"]
    ordering = ("-date",)

    def ref(self, obj):
        return obj.block_code or (f"{obj.start_time}-{obj.end_time}" if obj.start_time and obj.end_time else "—")

    def accion_cerrar_sesiones(self, request, queryset):
        cerradas = sum(1 for s in queryset if not s.is_closed)
        for s in queryset:
            if not s.is_closed:
                s.close(by_user=request.user)
        msg = f"{cerradas} sesión(es) cerrada(s)." if cerradas else "No había sesiones abiertas."
        self.message_user(request, msg, level=messages.SUCCESS if cerradas else messages.INFO)


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(AttendanceExportMixin, AuditSaveMixin, admin.ModelAdmin):
    list_display = ("id", "session", "student", "status", "minutes_late", "justification", "created_at")
    list_filter = ("status", "session__course_subject__subject", ("session__date", admin.DateFieldListFilter))
    search_fields = ("student__first_name", "student__last_name", "notes")
    readonly_fields = ("created_at", "updated_at")
    actions = ["export_as_csv", "export_as_excel"]


@admin.register(AttendanceJustification)
class AttendanceJustificationAdmin(AuditSaveMixin, admin.ModelAdmin):
    list_display = ("id", "student", "date", "session", "category", "status", "decided_by", "decided_at")
    list_filter = ("status", "category", ("date", admin.DateFieldListFilter))
    search_fields = ("reason", "decision_notes", "student__first_name", "student__last_name")
    readonly_fields = ("created_at", "updated_at", "decided_by", "decided_at")
    actions = ["aprobar", "rechazar", "anular"]

    @admin.action(description="Aprobar seleccionadas")
    def aprobar(self, request, queryset):
        for j in queryset.filter(status__in=[JustificationStatus.PENDIENTE, JustificationStatus.RECHAZADA]):
            j.approve(by_user=request.user)
        self.message_user(request, "Justificaciones aprobadas correctamente.", messages.SUCCESS)

    @admin.action(description="Rechazar seleccionadas")
    def rechazar(self, request, queryset):
        for j in queryset.filter(status__in=[JustificationStatus.PENDIENTE, JustificationStatus.APROBADA]):
            j.reject(by_user=request.user)
        self.message_user(request, "Justificaciones rechazadas correctamente.", messages.WARNING)

    @admin.action(description="Anular seleccionadas")
    def anular(self, request, queryset):
        for j in queryset.exclude(status=JustificationStatus.ANULADA):
            j.annul(by_user=request.user)
        self.message_user(request, "Justificaciones anuladas correctamente.", messages.INFO)


# ======================================================
# AttendanceSummary
# ======================================================
@admin.register(AttendanceSummary)
class AttendanceSummaryAdmin(admin.ModelAdmin):
    list_display = ("student", "course_subject", "period", "total", "presentes", "ausentes", "justificadas", "atrasos", "actualizado_en")
    list_filter = ("period", "course_subject__course__grade", "course_subject__subject")
    search_fields = ("student__first_name", "student__last_name", "course_subject__subject__name")
    readonly_fields = ("actualizado_en",)
    ordering = ("student__last_name",)

    @admin.action(description="Exportar como CSV")
    def export_as_csv(self, request, queryset):
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Estudiante", "Curso–Asignatura", "Período", "Total", "Presentes", "Ausentes", "Justificadas", "Atrasos", "Actualizado en"])
        for r in queryset.select_related("student", "course_subject", "period"):
            writer.writerow([
                smart_str(r.student), smart_str(r.course_subject), smart_str(r.period),
                r.total, r.presentes, r.ausentes, r.justificadas, r.atrasos,
                localtime(r.actualizado_en).strftime("%Y-%m-%d %H:%M"),
            ])
        response = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="resumen_asistencia_{timezone.now():%Y%m%d_%H%M}.csv"'
        return response

    actions = ["export_as_csv"]
