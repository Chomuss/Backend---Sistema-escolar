# apps/pda/admin.py
from __future__ import annotations

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .choices import PlanStatus, ReferralStatus
from .models import (
    ClosureReport,
    GuardianCommunication,
    IntakeAssessment,
    PDADocument,
    PlanObjective,
    ProgressReview,
    Referral,
    Session,
    SessionAttendance,
    SupportPlan,
)
from .services import export_sessions_csv, update_plan_status, update_referral_status


# =========================
# Inlines válidos
# =========================
class IntakeInline(admin.StackedInline):
    model = IntakeAssessment
    extra = 0
    readonly_fields = ("created_at", "updated_at")


class ObjectiveInline(admin.TabularInline):
    model = PlanObjective
    extra = 0
    fields = ("domain", "title", "status", "due_date", "progress_percent")
    readonly_fields = ("created_at", "updated_at")


class AttendanceInline(admin.TabularInline):
    model = SessionAttendance
    extra = 0
    fields = ("student", "mark", "notes", "recorded_by")
    readonly_fields = ("created_at",)


# =========================
# Referral
# =========================
@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "course", "status_badge", "priority", "referred_by", "referred_at")
    list_filter = ("status", "priority", "course")
    search_fields = ("description", "student__first_name", "student__last_name")
    date_hierarchy = "referred_at"
    inlines = (IntakeInline,)  # DocumentInline eliminado
    readonly_fields = ("created_at", "updated_at")

    def status_badge(self, obj):
        colors = {
            "NEW": "#eef", "REV": "#fff3cd", "ACC": "#e6ffed",
            "REJ": "#fdecea", "CXL": "#f2f2f2"
        }
        return format_html(
            '<span style="padding:2px 6px;border-radius:6px;background:{};">{}</span>',
            colors.get(obj.status, "#eee"),
            obj.get_status_display(),
        )
    status_badge.short_description = "Estado"

    # Acciones masivas
    @admin.action(description="Marcar en evaluación")
    def action_mark_review(self, request, queryset):
        ok = 0
        for r in queryset:
            update_referral_status(referral=r, new_status=ReferralStatus.UNDER_REVIEW)
            ok += 1
        self.message_user(request, _(f"{ok} derivación(es) actualizadas a 'En evaluación'."), level=messages.INFO)

    @admin.action(description="Aceptar derivaciones")
    def action_accept(self, request, queryset):
        ok = 0
        for r in queryset:
            update_referral_status(referral=r, new_status=ReferralStatus.ACCEPTED)
            ok += 1
        self.message_user(request, _(f"{ok} derivación(es) aceptadas."), level=messages.SUCCESS)

    @admin.action(description="Rechazar derivaciones")
    def action_reject(self, request, queryset):
        ok = 0
        for r in queryset:
            update_referral_status(referral=r, new_status=ReferralStatus.REJECTED)
            ok += 1
        self.message_user(request, _(f"{ok} derivación(es) rechazadas."), level=messages.WARNING)

    actions = ["action_mark_review", "action_accept", "action_reject"]


# =========================
# SupportPlan
# =========================
@admin.register(SupportPlan)
class SupportPlanAdmin(admin.ModelAdmin):
    list_display = ("id", "student_label", "owner", "status_badge", "start_date", "end_date")
    list_filter = ("status", "owner")
    search_fields = ("notes", "referral__student__first_name", "referral__student__last_name")
    inlines = (ObjectiveInline,)  # DocumentInline eliminado
    readonly_fields = ("created_at", "updated_at")

    def student_label(self, obj):
        return str(obj.referral.student)
    student_label.short_description = "Estudiante"

    def status_badge(self, obj):
        colors = {
            "DRF": "#eef", "ACT": "#e6ffed", "HLD": "#e0f7fa",
            "CMP": "#e8eaf6", "DRP": "#fff3cd", "CXL": "#f2f2f2"
        }
        return format_html(
            '<span style="padding:2px 6px;border-radius:6px;background:{};">{}</span>',
            colors.get(obj.status, "#eee"),
            obj.get_status_display(),
        )

    @admin.action(description="Activar planes seleccionados")
    def action_activate(self, request, queryset):
        ok, fail = 0, 0
        for p in queryset:
            try:
                update_plan_status(plan=p, new_status=PlanStatus.ACTIVE)
                ok += 1
            except Exception:
                fail += 1
        if ok:
            self.message_user(request, _(f"{ok} plan(es) activados."), level=messages.SUCCESS)
        if fail:
            self.message_user(request, _(f"{fail} plan(es) no pudieron activarse."), level=messages.WARNING)

    @admin.action(description="Pausar planes seleccionados")
    def action_hold(self, request, queryset):
        ok = 0
        for p in queryset:
            update_plan_status(plan=p, new_status=PlanStatus.ON_HOLD)
            ok += 1
        self.message_user(request, _(f"{ok} plan(es) en pausa."), level=messages.INFO)

    @admin.action(description="Cerrar (completado) planes seleccionados")
    def action_complete(self, request, queryset):
        ok = 0
        for p in queryset:
            update_plan_status(plan=p, new_status=PlanStatus.COMPLETED)
            ok += 1
        self.message_user(request, _(f"{ok} plan(es) completados."), level=messages.INFO)

    actions = ["action_activate", "action_hold", "action_complete"]


# =========================
# Sessions
# =========================
@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("id", "student_label", "professional", "type", "status_badge", "start", "end", "room")
    list_filter = ("status", "type", "professional", "room")
    search_fields = ("notes", "materials", "homework", "referral__student__first_name", "referral__student__last_name")
    date_hierarchy = "start"
    inlines = (AttendanceInline,)  # DocumentInline eliminado
    readonly_fields = ("created_at", "updated_at")

    def student_label(self, obj):
        return str(obj.referral.student)

    def status_badge(self, obj):
        colors = {
            "SCH": "#eef", "ATT": "#e6ffed", "LAT": "#fff3cd",
            "EXC": "#e0f7fa", "MIS": "#fdecea", "CXL": "#f2f2f2"
        }
        return format_html(
            '<span style="padding:2px 6px;border-radius:6px;background:{};">{}</span>',
            colors.get(obj.status, "#eee"),
            obj.get_status_display(),
        )

    @admin.action(description="Exportar sesiones seleccionadas a CSV")
    def action_export_csv(self, request, queryset):
        csv_text = export_sessions_csv(queryset)
        resp = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="pda_sessions_selected.csv"'
        return resp

    actions = ["action_export_csv"]


# =========================
# Resto de modelos
# =========================
@admin.register(PlanObjective)
class PlanObjectiveAdmin(admin.ModelAdmin):
    list_display = ("id", "plan", "domain", "title", "status", "due_date", "progress_percent")
    list_filter = ("status", "domain", "teacher")
    search_fields = ("title", "description", "subject")
    readonly_fields = ("created_at", "updated_at")


@admin.register(SessionAttendance)
class SessionAttendanceAdmin(admin.ModelAdmin):
    list_display = ("session", "student", "mark", "recorded_by", "created_at")
    list_filter = ("mark", "recorded_by")
    search_fields = ("student__first_name", "student__last_name", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(GuardianCommunication)
class GuardianCommunicationAdmin(admin.ModelAdmin):
    list_display = ("id", "referral", "plan", "audience", "channel", "subject", "communication_at", "by")
    list_filter = ("audience", "channel")
    search_fields = ("subject", "summary")
    date_hierarchy = "communication_at"
    readonly_fields = ("created_at", "updated_at")


@admin.register(ProgressReview)
class ProgressReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "plan", "outcome", "reviewed_at")
    list_filter = ("outcome",)
    date_hierarchy = "reviewed_at"
    readonly_fields = ("created_at", "updated_at")


@admin.register(ClosureReport)
class ClosureReportAdmin(admin.ModelAdmin):
    list_display = ("id", "plan", "exit_type", "exit_date", "risk_level", "delivered_to_guardian")
    list_filter = ("exit_type", "risk_level", "delivered_to_guardian")
    date_hierarchy = "exit_date"
    readonly_fields = ("created_at", "updated_at")


@admin.register(PDADocument)
class PDADocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "content_type", "object_id", "title", "uploaded_by", "created_at")
    search_fields = ("title", "notes")
    readonly_fields = ("created_at", "updated_at")
