from django.contrib import admin
from django.utils.html import format_html

from .models import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Subject,
    TeacherAssignment,
)


# ===========================
# Academic Period
# ===========================
@admin.register(AcademicPeriod)
class AcademicPeriodAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("-start_date",)
    readonly_fields = ("created_at", "updated_at")
    actions = ["marcar_activo_unico"]

    @admin.action(description="Marcar seleccionado(s) como periodo activo (único)")
    def marcar_activo_unico(self, request, queryset):
        AcademicPeriod.objects.update(is_active=False)
        queryset.update(is_active=True)


# ===========================
# Course
# ===========================
@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("label", "period", "grade", "section", "capacity", "homeroom_teacher", "is_active")
    list_filter = ("period", "grade", "is_active")
    search_fields = ("alias", "section", "homeroom_teacher__username", "homeroom_teacher__first_name", "homeroom_teacher__last_name")
    autocomplete_fields = ("homeroom_teacher",)
    ordering = ("period", "grade", "section")
    readonly_fields = ("created_at", "updated_at")


# ===========================
# Subject
# ===========================
@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "short_name", "area", "active")
    list_filter = ("area", "active")
    search_fields = ("code", "name", "short_name")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


# ===========================
# CourseSubject
# ===========================
@admin.register(CourseSubject)
class CourseSubjectAdmin(admin.ModelAdmin):
    list_display = ("course", "subject", "teacher_label", "weekly_hours", "is_elective", "active")
    list_filter = ("course__period", "course__grade", "subject__area", "is_elective", "active")
    search_fields = (
        "course__section",
        "subject__name",
        "subject__code",
        "teacher__first_name",
        "teacher__last_name",
    )
    autocomplete_fields = ("course", "subject", "teacher")
    ordering = ("course__period__start_date", "course__grade", "course__section", "subject__name")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Docente responsable")
    def teacher_label(self, obj):
        if obj.teacher:
            color = "#1b5e20" if obj.teacher.is_active else "#9e9e9e"
            return format_html(
                '<span style="color:{};">{}</span>',
                color,
                obj.teacher.get_full_name() or obj.teacher.username,
            )
        return format_html('<span style="color:#b71c1c;">(Sin asignar)</span>')


# ===========================
# TeacherAssignment
# ===========================
@admin.register(TeacherAssignment)
class TeacherAssignmentAdmin(admin.ModelAdmin):
    list_display = ("course_subject", "teacher", "role", "start_date", "end_date", "is_active")
    list_filter = ("role", "start_date", "end_date", "course_subject__course__period")
    search_fields = ("teacher__username", "teacher__first_name", "teacher__last_name", "course_subject__subject__name")
    autocomplete_fields = ("teacher", "course_subject")
    ordering = ("-start_date",)
    readonly_fields = ("created_at", "updated_at")


# ===========================
# AcademicCalendarEvent
# ===========================
@admin.register(AcademicCalendarEvent)
class AcademicCalendarEventAdmin(admin.ModelAdmin):
    list_display = ("title", "period", "event_type", "start", "end", "location")
    list_filter = ("period", "event_type", "start")
    search_fields = ("title", "location")
    ordering = ("-start",)
    readonly_fields = ("created_at", "updated_at")
