from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework import serializers

from .choices import ParticipantRole, ThreadType
from .models import Draft, Message, MessageAttachment, MessageReceipt, Thread, ThreadParticipant
from .services import AttachmentIn, DraftService, MessageService, ReceiptService, ThreadService
from .validators import (
    ensure_can_manage_thread,
    ensure_user_in_thread,
    validate_attachments,
    validate_can_message,
    validate_group_participants,
    validate_role_change,
    validate_thread_rename,
)

# Tipado seguro para User
if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# =========================================================
# Helpers
# =========================================================
def _user_pk(u: Any) -> int:
    return u.id if hasattr(u, "id") else int(u)


# =========================================================
# Attachments
# =========================================================
class MessageAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageAttachment
        fields = ["id", "filename", "size", "content_type", "file", "created_at"]
        read_only_fields = ["id", "created_at"]


# =========================================================
# Message Receipts (read-only)
# =========================================================
class MessageReceiptSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MessageReceipt
        fields = ["id", "user_id", "status", "status_label", "timestamp"]
        read_only_fields = ["id", "user_id", "status", "status_label", "timestamp"]


# =========================================================
# Message
# =========================================================
class MessageReadSerializer(serializers.ModelSerializer):
    sender_id = serializers.IntegerField(source="sender.id", read_only=True)
    sender_username = serializers.CharField(source="sender.username", read_only=True)
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    visibility_label = serializers.CharField(source="get_visibility_display", read_only=True)
    attachments = MessageAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = Message
        fields = [
            "id", "thread", "sender_id", "sender_username",
            "type", "type_label", "visibility", "visibility_label",
            "body", "has_attachments", "system_event",
            "sent_at", "edited_at",
            "attachments",
        ]
        read_only_fields = [
            "id", "sender_id", "sender_username", "type_label", "visibility_label",
            "has_attachments", "system_event", "sent_at", "edited_at", "attachments"
        ]


class MessageWriteSerializer(serializers.ModelSerializer):
    attachments = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        required=False, write_only=True
    )

    class Meta:
        model = Message
        fields = ["thread", "body", "attachments"]

    def validate(self, attrs):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = attrs.get("thread")
        body = (attrs.get("body") or "").strip()
        files = self.initial_data.get("attachments") or []

        if not thread:
            raise ValidationError("Debe indicar el hilo.")
        ensure_user_in_thread(user, thread)
        validate_can_message(user, thread)

        if not body and not files:
            raise ValidationError("El mensaje no puede estar vacío.")

        validate_attachments(files)
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = validated_data["thread"]
        body: str = (validated_data.get("body") or "").strip()
        files = self.initial_data.get("attachments") or []

        atts: list[AttachmentIn] = []
        for f in files:
            atts.append(AttachmentIn(
                file=f,
                filename=getattr(f, "name", ""),
                content_type=getattr(f, "content_type", None),
                size=getattr(f, "size", None),
            ))
        msg = MessageService.send_text(user, thread, body, atts)
        return msg


# =========================================================
# Thread Participants
# =========================================================
class ThreadParticipantSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    is_muted = serializers.BooleanField(read_only=True)

    class Meta:
        model = ThreadParticipant
        fields = [
            "id", "thread", "user_id", "username",
            "role", "role_label",
            "muted_until", "is_muted",
            "archived", "pinned",
            "unread_count", "last_read_at",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "thread", "user_id", "username", "role_label",
            "is_muted", "unread_count", "last_read_at",
            "created_at", "updated_at",
        ]


# =========================================================
# Thread
# =========================================================
class ThreadReadSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    participants = ThreadParticipantSerializer(many=True, read_only=True)
    participants_count = serializers.SerializerMethodField()
    last_message_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Thread
        fields = [
            "id", "type", "type_label", "title", "created_by",
            "last_message_at",
            "participants_count", "participants",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "type_label", "last_message_at",
            "participants_count", "participants",
            "created_at", "updated_at",
        ]

    def get_participants_count(self, obj: Thread) -> int:
        return obj.participants.count()


class ThreadWriteSerializer(serializers.ModelSerializer):
    other_user_id = serializers.IntegerField(write_only=True, required=False)
    user_ids = serializers.ListField(child=serializers.IntegerField(), write_only=True, required=False)

    class Meta:
        model = Thread
        fields = ["id", "type", "title", "other_user_id", "user_ids"]

    def validate(self, attrs):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        ttype = attrs.get("type", getattr(self.instance, "type", None))
        title = attrs.get("title", getattr(self.instance, "title", ""))

        if ttype == ThreadType.DIRECT:
            other_id = self.initial_data.get("other_user_id")
            if not other_id:
                raise ValidationError("Debe indicar 'other_user_id' para un hilo directo.")
            if int(other_id) == _user_pk(actor):
                raise ValidationError("No puedes crear un hilo directo contigo mismo.")
        elif ttype == ThreadType.GROUP:
            user_ids = self.initial_data.get("user_ids") or []
            if not user_ids:
                raise ValidationError("Debe indicar 'user_ids' para un grupo.")
            validate_group_participants(user_ids)
            if not title or not (title or "").strip():
                raise ValidationError("Debe indicar un 'title' para el grupo.")
        elif ttype == ThreadType.COURSE:
            pass
        elif ttype == ThreadType.BROADCAST:
            if not title or not (title or "").strip():
                raise ValidationError("Debe indicar un 'title' para difusión.")
        else:
            raise ValidationError("Tipo de hilo inválido.")
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        ttype = validated_data["type"]

        if ttype == ThreadType.DIRECT:
            other_id = int(self.initial_data.get("other_user_id"))
            return ThreadService.create_direct(actor, get_user_model().objects.get(pk=other_id))

        if ttype == ThreadType.GROUP:
            title = validated_data.get("title", "").strip()
            user_ids: Sequence[int] = list(set(self.initial_data.get("user_ids") or []))
            return ThreadService.create_group(actor, title, user_ids)

        if ttype == ThreadType.BROADCAST:
            title = validated_data.get("title", "").strip()
            thread = ThreadService.create_group(actor, title, [actor.id])
            return thread

        thread = Thread.objects.create(type=ttype, title=validated_data.get("title", "").strip(), created_by=actor)
        ThreadParticipant.objects.create(thread=thread, user=actor, role=ParticipantRole.OWNER)
        return thread

    def update(self, instance, validated_data):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        new_title = validated_data.get("title", None)
        if new_title is not None:
            ThreadService.rename(actor, instance, new_title)
        return instance


# =========================================================
# Acciones (payload serializers)
# =========================================================
class ThreadRenameSerializer(serializers.Serializer):
    title = serializers.CharField()

    def validate(self, attrs):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        thread: Thread = self.context["thread"]
        validate_thread_rename(thread, actor, attrs["title"])
        return attrs


class ThreadParticipantsAddSerializer(serializers.Serializer):
    user_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)

    def validate(self, attrs):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        thread: Thread = self.context["thread"]
        ensure_can_manage_thread(actor, thread)
        return attrs

    def save(self, **kwargs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        ThreadService.add_participants(actor, thread, self.validated_data["user_ids"])
        return {"added": len(set(self.validated_data["user_ids"]))}


class ThreadParticipantsRemoveSerializer(serializers.Serializer):
    user_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)

    def validate(self, attrs):
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        thread: Thread = self.context["thread"]
        ensure_can_manage_thread(actor, thread)
        return attrs

    def save(self, **kwargs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        ThreadService.remove_participants(actor, thread, self.validated_data["user_ids"])
        return {"removed": len(set(self.validated_data["user_ids"]))}


class ThreadLeaveSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        ThreadService.leave(thread, actor)
        return {"left": True}


class ThreadToggleSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()

    def save(self, **kwargs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        action: str = self.context["action"]  # "mute", "archive", "pin", "unmute", "unarchive", "unpin"
        if action == "mute":
            ThreadService.mute(thread, actor, hours=24)
        elif action == "unmute":
            ThreadService.unmute(thread, actor)
        elif action == "archive":
            ThreadService.archive(thread, actor, archived=True)
        elif action == "unarchive":
            ThreadService.archive(thread, actor, archived=False)
        elif action == "pin":
            ThreadService.pin(thread, actor, pinned=True)
        elif action == "unpin":
            ThreadService.pin(thread, actor, pinned=False)
        return {"ok": True}


class ThreadRoleChangeSerializer(serializers.Serializer):
    target_user_id = serializers.IntegerField()
    new_role = serializers.ChoiceField(choices=ParticipantRole.choices)

    def validate(self, attrs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        target = get_user_model().objects.get(pk=attrs["target_user_id"])
        validate_role_change(thread, actor, target, attrs["new_role"])
        return attrs

    def save(self, **kwargs):
        thread: Thread = self.context["thread"]
        request = self.context.get("request")
        actor: User = getattr(request, "user", None)
        target = get_user_model().objects.get(pk=self.validated_data["target_user_id"])
        ThreadService.change_role(actor, thread, target, self.validated_data["new_role"])
        return {"ok": True}


class MessageSendSerializer(serializers.Serializer):
    thread = serializers.PrimaryKeyRelatedField(queryset=Thread.objects.all())
    body = serializers.CharField(allow_blank=True, required=False)
    attachments = serializers.ListField(child=serializers.FileField(), required=False)

    def validate(self, attrs):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = attrs["thread"]
        body = (attrs.get("body") or "").strip()
        files = self.initial_data.get("attachments") or []
        ensure_user_in_thread(user, thread)
        validate_can_message(user, thread)
        if not body and not files:
            raise ValidationError("El mensaje no puede estar vacío.")
        validate_attachments(files)
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = validated_data["thread"]
        body = (validated_data.get("body") or "").strip()
        files = self.initial_data.get("attachments") or []
        atts = [
            AttachmentIn(
                file=f,
                filename=getattr(f, "name", ""),
                content_type=getattr(f, "content_type", None),
                size=getattr(f, "size", None),
            )
            for f in files
        ]
        return MessageService.send_text(user, thread, body, atts)


class ThreadMarkReadSerializer(serializers.Serializer):
    until_message_id = serializers.IntegerField(required=False)

    def save(self, **kwargs):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = self.context["thread"]
        n = ReceiptService.mark_read_thread(user, thread, self.validated_data.get("until_message_id"))
        return {"marked": n}


# =========================================================
# Drafts (borradores)
# =========================================================
class DraftReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Draft
        fields = ["id", "thread", "user", "body", "updated_at"]
        read_only_fields = ["id", "thread", "user", "updated_at"]


class DraftWriteSerializer(serializers.Serializer):
    body = serializers.CharField(allow_blank=True, required=False)

    def save(self, **kwargs):
        request = self.context.get("request")
        user: User = getattr(request, "user", None)
        thread: Thread = self.context["thread"]
        body = self.validated_data.get("body", "")
        draft = DraftService.save(thread, user, body)
        return {"id": draft.id, "updated_at": draft.updated_at}
