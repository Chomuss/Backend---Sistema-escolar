from django.contrib import admin, messages
from django.utils.translation import gettext_lazy as _

from .models import Room, ScheduleException, TeacherAvailability, TimeBlock, WeekDay, WeeklySlot
from .services import ConflictEngine


@admin.register(TimeBlock)
class TimeBlockAdmin(admin.ModelAdmin):
    list_display = ("id", "period", "code", "start_time", "end_time", "label")
    list_filter = ("period",)
    search_fields = ("code", "label", "period__name")
    ordering = ("period__start_date", "start_time")
    readonly_fields = ("created_at", "updated_at")


@admin.register(WeeklySlot)
class WeeklySlotAdmin(admin.ModelAdmin):
    list_display = (
        "id", "period", "course_subject", "day_of_week_display",
        "block_or_time", "room", "teacher_override", "is_active"
    )
    list_filter = (
        "period", "is_active",
        "course_subject__course__grade",
        "course_subject__course__section",
        "course_subject__subject",
        "day_of_week",
    )
    search_fields = (
        "notes", "course_subject__course__section",
        "course_subject__subject__name", "period__name"
    )
    ordering = ("period__start_date", "day_of_week", "time_block__start_time", "start_time")
    readonly_fields = ("created_at", "updated_at")
    actions = ["accion_validar_choques", "accion_activar", "accion_desactivar"]

    fieldsets = (
        (None, {
            "fields": ("period", "course_subject", ("day_of_week",),)
        }),
        (_("Horario"), {
            "fields": (("time_block",), ("start_time", "end_time"))
        }),
        (_("Recursos"), {
            "fields": (("room", "teacher_override"),)
        }),
        (_("Estado"), {
            "fields": (("is_active",), "notes")
        }),
        (_("Metadatos"), {
            "classes": ("collapse",),
            "fields": (("created_at", "updated_at"),)
        }),
    )

    @admin.display(description="Día")
    def day_of_week_display(self, obj):
        try:
            return WeekDay(obj.day_of_week).label
        except Exception:
            return obj.day_of_week

    @admin.display(description="Bloque / Rango")
    def block_or_time(self, obj):
        if obj.time_block_id:
            tb = obj.time_block
            return f"{tb.code} ({tb.start_time}-{tb.end_time})"
        if obj.start_time and obj.end_time:
            return f"{obj.start_time}-{obj.end_time}"
        return "—"

    @admin.action(description="Validar choques (sala/docente)")
    def accion_validar_choques(self, request, queryset):
        qs = queryset.filter(is_active=True)
        conflicts = ConflictEngine.find_weekly_conflicts(qs=qs)
        total = sum(len(v) for v in conflicts.values())
        summary = ConflictEngine.export_summary(conflicts)

        if total:
            for ctype, items in conflicts.items():
                if not items:
                    continue
                first = items[0]
                msg = f"{ctype.replace('_', ' ').title()}: día {first['day']} – slots {first['slot_a']} y {first['slot_b']}"
                self.message_user(request, msg, level=messages.WARNING)
            self.message_user(request, f"{summary}", level=messages.WARNING)
        else:
            self.message_user(request, "Sin choques detectados en la selección.", level=messages.SUCCESS)

    @admin.action(description="Activar seleccionados")
    def accion_activar(self, request, queryset):
        n = queryset.update(is_active=True)
        self.message_user(request, f"{n} slot(s) activado(s).", level=messages.SUCCESS)

    @admin.action(description="Desactivar seleccionados")
    def accion_desactivar(self, request, queryset):
        n = queryset.update(is_active=False)
        self.message_user(request, f"{n} slot(s) desactivado(s).", level=messages.INFO)


@admin.register(ScheduleException)
class ScheduleExceptionAdmin(admin.ModelAdmin):
    list_display = ("id", "weekly_slot", "date", "type", "new_room", "new_teacher")
    list_filter = ("type", ("date", admin.DateFieldListFilter))
    search_fields = ("notes",)
    ordering = ("-date",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(TeacherAvailability)
class TeacherAvailabilityAdmin(admin.ModelAdmin):
    list_display = ("id", "teacher", "period", "day_of_week", "start_time", "end_time")
    list_filter = ("period", "day_of_week")
    search_fields = ("teacher__username", "period__name", "notes")
    ordering = ("teacher", "day_of_week", "start_time")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "building", "capacity", "active")
    list_filter = ("active", "building")
    search_fields = ("name", "building", "resources")
    ordering = ("building", "name")
