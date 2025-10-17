from datetime import timezone

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .models import Evaluation, EvaluationGrade, GradeStatus, PeriodClosure


# ===========================
# Inlines
# ===========================
class EvaluationGradeInline(admin.TabularInline):
    model = EvaluationGrade
    extra = 0
    fields = ("student", "grade", "status", "comment", "created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request, obj=None):
        return bool(obj and not obj.is_locked)

    def has_change_permission(self, request, obj=None):
        return bool(obj and not obj.is_locked)

    def has_delete_permission(self, request, obj=None):
        return bool(obj and not obj.is_locked)


# ===========================
# Evaluaciones
# ===========================
@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "title", "period", "course_subject", "date",
        "type", "weight", "is_published", "is_locked",
        "avg_colored", "grades_count",
    )
    list_filter = (
        "period",
        "course_subject__course__grade",
        "course_subject__course__section",
        "course_subject__subject",
        "type", "is_published", "is_locked",
        ("date", admin.DateFieldListFilter),
    )
    search_fields = ("title", "notes", "course_subject__subject__name", "period__name")
    ordering = ("-date", "title")
    readonly_fields = ("avg_cache", "created_at", "updated_at")
    inlines = [EvaluationGradeInline]
    actions = [
        "accion_publicar", "accion_ocultar",
        "accion_bloquear", "accion_desbloquear",
        "accion_exportar_csv", "accion_exportar_excel"
    ]

    fieldsets = (
        (None, {
            "fields": ("course_subject", "period", "title", ("type", "date"), "weight")
        }),
        (_("Estado"), {
            "fields": (("is_published", "is_locked"), "avg_cache")
        }),
        (_("Adjuntos / Notas"), {
            "fields": ("attachment", "notes")
        }),
        (_("Metadatos"), {
            "classes": ("collapse",),
            "fields": (("created_at", "updated_at"),)
        }),
    )

    # ------------------------
    # Personalizaciones
    # ------------------------
    @admin.display(description="Notas")
    def grades_count(self, obj):
        return obj.grades.count()

    @admin.display(description="Promedio", ordering="avg_cache")
    def avg_colored(self, obj):
        if obj.avg_cache is None:
            return "—"
        val = obj.avg_cache
        color = "#d4edda" if val >= 5.5 else "#fff3cd" if val >= 4.0 else "#f8d7da"
        return format_html(
            '<b style="background-color:{};padding:2px 6px;border-radius:4px;">{}</b>', color, val
        )

    # ------------------------
    # Acciones masivas
    # ------------------------
    @admin.action(description="Publicar evaluaciones seleccionadas")
    def accion_publicar(self, request, queryset):
        n = queryset.update(is_published=True)
        self.message_user(request, f"{n} evaluación(es) publicada(s).", level=messages.SUCCESS)

    @admin.action(description="Ocultar evaluaciones seleccionadas")
    def accion_ocultar(self, request, queryset):
        n = queryset.update(is_published=False)
        self.message_user(request, f"{n} evaluación(es) ocultada(s).", level=messages.INFO)

    @admin.action(description="Bloquear evaluaciones seleccionadas")
    def accion_bloquear(self, request, queryset):
        n = queryset.update(is_locked=True)
        self.message_user(request, f"{n} evaluación(es) bloqueada(s).", level=messages.WARNING)

    @admin.action(description="Desbloquear evaluaciones seleccionadas")
    def accion_desbloquear(self, request, queryset):
        n = 0
        for ev in queryset:
            try:
                ev.unlock()
                n += 1
            except Exception as e:
                self.message_user(request, f"No se pudo desbloquear {ev}: {e}", level=messages.ERROR)
        if n:
            self.message_user(request, f"{n} evaluación(es) desbloqueada(s).", level=messages.SUCCESS)

    # ------------------------
    # Exportaciones
    # ------------------------
    @admin.action(description="Exportar CSV")
    def accion_exportar_csv(self, request, queryset):
        """
        Exporta una o varias evaluaciones a CSV.
        """
        rows = [["evaluation_id", "evaluation_title", "student", "grade", "status", "comment"]]
        for ev in queryset.prefetch_related("grades__student"):
            for g in ev.grades.all():
                rows.append([
                    ev.id, ev.title, g.student.full_name, str(g.grade),
                    g.get_status_display(), g.comment
                ])

        out = "\ufeff" + "\n".join([",".join(map(str, row)) for row in rows])
        resp = HttpResponse(out, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="evaluaciones_export_{queryset.count()}_{request.user.username}.csv"'
        return resp

    @admin.action(description="Exportar Excel")
    def accion_exportar_excel(self, request, queryset):
        try:
            import io

            from openpyxl import Workbook
        except ImportError:
            self.message_user(request, "openpyxl no instalado.", level=messages.ERROR)
            return

        wb = Workbook()
        ws = wb.active
        ws.title = "Evaluaciones"
        ws.append(["Evaluación", "Estudiante", "Nota", "Estado", "Comentario"])

        for ev in queryset.prefetch_related("grades__student"):
            for g in ev.grades.all():
                ws.append([ev.title, g.student.full_name, float(g.grade), g.get_status_display(), g.comment])

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        resp = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resp["Content-Disposition"] = f'attachment; filename="evaluaciones_export_{timezone.now():%Y%m%d_%H%M}.xlsx"'
        return resp

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.is_locked:
            ro.extend(["course_subject", "period", "title", "type", "date", "weight",
                       "attachment", "notes", "is_published"])
        return ro


# ===========================
# Notas de evaluación
# ===========================
@admin.register(EvaluationGrade)
class EvaluationGradeAdmin(admin.ModelAdmin):
    list_display = ("id", "evaluation", "student", "grade", "status", "created_at")
    list_filter = (
        "status",
        "evaluation__period",
        "evaluation__course_subject__course__grade",
        "evaluation__course_subject__course__section",
        "evaluation__course_subject__subject",
    )
    search_fields = ("comment", "student__first_name", "student__last_name")
    ordering = ("evaluation", "student")
    readonly_fields = ("created_at", "updated_at")
    actions = ["accion_anular", "accion_restaurar"]

    @admin.action(description="Anular notas seleccionadas")
    def accion_anular(self, request, queryset):
        n = queryset.update(status=GradeStatus.ANULADO)
        self.message_user(request, f"{n} nota(s) anulada(s).", level=messages.WARNING)

    @admin.action(description="Restaurar notas anuladas")
    def accion_restaurar(self, request, queryset):
        n = queryset.filter(status=GradeStatus.ANULADO).update(status=GradeStatus.VIGENTE)
        self.message_user(request, f"{n} nota(s) restaurada(s).", level=messages.SUCCESS)

    def has_change_permission(self, request, obj=None):
        if obj and obj.evaluation.is_locked:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.evaluation.is_locked:
            return False
        return super().has_delete_permission(request, obj)


# ===========================
# Cierre de periodo
# ===========================
@admin.register(PeriodClosure)
class PeriodClosureAdmin(admin.ModelAdmin):
    list_display = (
        "id", "course_subject", "period",
        "is_closed", "weights_sum_snapshot", "weights_exact_100",
        "closed_by", "closed_at",
    )
    list_filter = (
        "is_closed",
        "period",
        "course_subject__course__grade",
        "course_subject__course__section",
        "course_subject__subject",
    )
    search_fields = ("notes", "period__name", "course_subject__subject__name")
    ordering = ("-created_at",)
    readonly_fields = (
        "closed_by", "closed_at", "created_at",
        "updated_at", "weights_sum_snapshot", "weights_exact_100"
    )
    actions = ["accion_cerrar", "accion_reabrir"]

    @admin.action(description="Cerrar periodos seleccionados")
    def accion_cerrar(self, request, queryset):
        cerrados = 0
        for c in queryset:
            if not c.is_closed:
                try:
                    c.close(by_user=request.user, notes=c.notes or "Cierre desde admin.")
                    cerrados += 1
                except Exception as e:
                    self.message_user(request, f"No se pudo cerrar {c}: {e}", level=messages.ERROR)
        if cerrados:
            self.message_user(request, f"{cerrados} cierre(s) ejecutado(s).", level=messages.SUCCESS)

    @admin.action(description="Reabrir periodos seleccionados")
    def accion_reabrir(self, request, queryset):
        reabiertos = 0
        for c in queryset:
            if c.is_closed:
                try:
                    c.reopen(by_user=request.user, notes=c.notes or "Reapertura desde admin.")
                    reabiertos += 1
                except Exception as e:
                    self.message_user(request, f"No se pudo reabrir {c}: {e}", level=messages.ERROR)
        if reabiertos:
            self.message_user(request, f"{reabiertos} cierre(s) reabierto(s).", level=messages.INFO)
