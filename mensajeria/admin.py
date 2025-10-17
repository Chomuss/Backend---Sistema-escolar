from django.contrib import admin

from .choices import MessageVisibility
from .models import (
    Block,
    Draft,
    Message,
    MessageAttachment,
    MessageReceipt,
    Thread,
    ThreadParticipant,
)


class ThreadParticipantInline(admin.TabularInline):
    model = ThreadParticipant
    extra = 0
    autocomplete_fields = ("user",)
    readonly_fields = ("unread_count", "last_read_at", "created_at", "updated_at")

@admin.register(Thread)
class ThreadAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "title", "created_by", "last_message_at", "created_at")
    list_filter = ("type", "created_at")
    search_fields = ("title", "created_by__username")
    ordering = ("-last_message_at", "-id")
    inlines = [ThreadParticipantInline]
    readonly_fields = ("created_at", "updated_at", "last_message_at")

@admin.register(ThreadParticipant)
class ThreadParticipantAdmin(admin.ModelAdmin):
    list_display = ("id", "thread", "user", "role", "archived", "pinned", "unread_count", "muted_until")
    list_filter = ("role", "archived", "pinned")
    search_fields = ("thread__title", "user__username")
    ordering = ("-updated_at",)
    autocomplete_fields = ("thread", "user")

class MessageAttachmentInline(admin.TabularInline):
    model = MessageAttachment
    extra = 0
    readonly_fields = ("filename", "size", "content_type", "file", "created_at")

class MessageReceiptInline(admin.TabularInline):
    model = MessageReceipt
    extra = 0
    readonly_fields = ("user", "status", "timestamp")

@admin.action(description="Restaurar mensajes (quitar eliminado suave)")
def restore_msgs(modeladmin, request, queryset):
    queryset.update(visibility=MessageVisibility.ACTIVE)

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "thread", "sender", "visibility", "has_attachments", "sent_at", "edited_at")
    list_filter = ("visibility", "has_attachments", "sent_at")
    search_fields = ("body", "sender__username", "thread__title")
    ordering = ("-sent_at", "-id")
    inlines = [MessageAttachmentInline, MessageReceiptInline]
    actions = [restore_msgs]
    readonly_fields = ("created_at", "updated_at", "edited_at", "sent_at")

@admin.register(MessageAttachment)
class MessageAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "message", "filename", "size", "content_type", "created_at")
    search_fields = ("filename", "content_type")
    ordering = ("-created_at",)

@admin.register(MessageReceipt)
class MessageReceiptAdmin(admin.ModelAdmin):
    list_display = ("id", "message", "user", "status", "timestamp")
    list_filter = ("status",)
    search_fields = ("message__body", "user__username")
    ordering = ("-timestamp",)

@admin.register(Draft)
class DraftAdmin(admin.ModelAdmin):
    list_display = ("id", "thread", "user", "updated_at")
    search_fields = ("thread__title", "user__username")
    ordering = ("-updated_at",)

@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ("id", "blocked_by", "blocked_user", "reason", "created_at")
    search_fields = ("blocked_by__username", "blocked_user__username", "reason")
    ordering = ("-created_at",)
