from django.contrib import admin

from .choices import NotificationStatus
from .models import DeliveryLog, Notification, Subscription, Template, Topic


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "created_at")
    search_fields = ("name", "slug")
    ordering = ("-created_at",)

class DeliveryLogInline(admin.TabularInline):
    model = DeliveryLog
    extra = 0
    readonly_fields = ("backend", "outcome", "response_code", "response_body", "error", "latency_ms", "created_at")
    can_delete = False

@admin.action(description="Marcar como leídas")
def mark_read(modeladmin, request, queryset):
    for n in queryset:
        n.mark_read()

@admin.action(description="Reintentar entrega (pone en PENDING)")
def retry_pending(modeladmin, request, queryset):
    queryset.update(status=NotificationStatus.PENDING, eta=None)

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "recipient", "event_key", "channel", "status",
        "read_state", "priority", "created_at", "delivered_at", "read_at",
    )
    list_filter = (
        "channel", "status", "read_state", "category", "priority", "severity", "created_at",
    )
    search_fields = ("event_key", "recipient__username", "subject_rendered", "body_rendered")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    inlines = [DeliveryLogInline]
    actions = [mark_read, retry_pending]
    readonly_fields = ("created_at", "updated_at", "delivered_at", "read_at", "attempt_count", "last_attempt_at")

@admin.register(DeliveryLog)
class DeliveryLogAdmin(admin.ModelAdmin):
    list_display = ("id", "notification", "backend", "outcome", "latency_ms", "created_at")
    list_filter = ("backend", "outcome", "created_at")
    search_fields = ("notification__event_key", "response_code", "error")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "event_key", "channel", "pref", "quiet_policy", "muted_until", "created_at")
    list_filter = ("channel", "pref", "quiet_policy", "created_at")
    search_fields = ("user__username", "event_key")
    ordering = ("-created_at",)

@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("id", "event_key", "channel", "locale", "version", "active", "created_at")
    list_filter = ("channel", "locale", "active", "category")
    search_fields = ("event_key", "subject")
    ordering = ("-updated_at",)
