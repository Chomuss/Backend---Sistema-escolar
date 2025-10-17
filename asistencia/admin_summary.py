# apps/asistencia/admin_summary.py
import csv
import io

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone
from django.utils.encoding import smart_str
from django.utils.timezone import localtime
from openpyxl import Workbook

from asistencia.models_summary import AttendanceSummary


# ======================================================
# Exportación
# ======================================================
class ExportMixin:
    @admin.action(description="Exportar como CSV")
    def export_as_csv(self, request, queryset):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow([
            "Estudiante", "Curso–Asignatura", "Período",
            "Total", "Presentes", "Ausentes", "Justificadas", "Atrasos",
            "Actualizado en"
        ])
        for r in queryset.select_related("student", "course_subject", "period"):
            writer.writerow([
                smart_str(r.student),
                smart_str(r.course_subject),
                smart_str(r.period),
                r.total, r.presentes, r.ausentes, r.justificadas, r.atrasos,
                localtime(r.actualizado_en).strftime("%Y-%m-%d %H:%M"),
            ])
        response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="resumen_asistencia_{timezone.now():%Y%m%d_%H%M}.csv"'
        return response

    @admin.action(description="Exportar como Excel (XLSX)")
    def export_as_excel(self, request, queryset):
        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        headers = ["Estudiante", "Curso–Asignatura", "Período", "Total", "Presentes", "Ausentes", "Justificadas", "Atrasos", "Actualizado en"]
        ws.append(headers)
        for r in queryset.select_related("student", "course_subject", "period"):
            ws.append([
                str(r.student), str(r.course_subject), str(r.period),
                r.total, r.presentes, r.ausentes, r.justificadas, r.atrasos,
                localtime(r.actualizado_en).strftime("%Y-%m-%d %H:%M"),
            ])
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        response = HttpResponse(output, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="resumen_asistencia_{timezone.now():%Y%m%d_%H%M}.xlsx"'
        return response

# ======================================================
# Admin del Resumen
# ======================================================
@admin.register(AttendanceSummary)
class AttendanceSummaryAdmin(ExportMixin, admin.ModelAdmin):
    list_display = ("student", "course_subject", "period", "total", "presentes", "ausentes", "justificadas", "atrasos", "actualizado_en")
    list_filter = ("period", "course_subject__course__grade", "course_subject__subject")
    search_fields = ("student__first_name", "student__last_name", "course_subject__subject__name")
    readonly_fields = ("actualizado_en",)
    actions = ["export_as_csv", "export_as_excel"]
    ordering = ("student__last_name",)
