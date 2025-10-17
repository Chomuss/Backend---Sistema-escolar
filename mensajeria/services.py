# apps/mensajeria/services.py
from __future__ import annotations

from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError  # <-- IMPORTS QUE FALTABAN
from django.db import transaction
from django.db.models import F

from .choices import MessageType, MessageVisibility, ParticipantRole, ReceiptStatus, ThreadType
from .models import (
    Block,
    Draft,
    Message,
    MessageAttachment,
    MessageReceipt,
    Thread,
    ThreadParticipant,
)
from .validators import (
    ensure_can_manage_thread,
    ensure_user_in_thread,
    validate_attachments,
    validate_can_message,
    validate_group_participants,
    validate_role_change,
    validate_thread_rename,
)

# --- Tipado seguro para User ---
if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# =========================================================
# Señal/hook (opcional): emisión hacia "notificaciones"
# =========================================================
def _emit_message_created(message: Message, recipient_ids: list[int]) -> None:
    with suppress(Exception):
        from notificaciones.services.hooks import notify_many
        User = get_user_model()
        recipients = list(User.objects.filter(id__in=recipient_ids))
        preview = (message.body or "")[:100]
        notify_many(
            event_key="mensajeria.nuevo_mensaje",
            recipients=recipients,
            context={
                "thread_id": message.thread_id,
                "message_id": message.id,
                "sender_username": message.sender.username,
                "preview": preview,
            },
            dispatch_now=True,
        )

# =========================================================
# Thread Service
# =========================================================
class ThreadService:
    @staticmethod
    @transaction.atomic
    def create_direct(creator: User, other_user: User) -> Thread:
        if creator.id == other_user.id:
            raise ValidationError("No puedes crear un hilo directo contigo mismo.")

        existing = (ThreadParticipant.objects
                    .filter(thread__type=ThreadType.DIRECT, user_id__in=[creator.id, other_user.id])
                    .values("thread_id")
                    .values_list("thread_id", flat=True))

        for thread_id in set(existing):
            users = list(ThreadParticipant.objects.filter(thread_id=thread_id).values_list("user_id", flat=True))
            if set(users) == {creator.id, other_user.id}:
                return Thread.objects.get(id=thread_id)

        t = Thread.objects.create(type=ThreadType.DIRECT, created_by=creator)
        ThreadParticipant.objects.bulk_create([
            ThreadParticipant(thread=t, user=creator, role=ParticipantRole.OWNER),
            ThreadParticipant(thread=t, user=other_user, role=ParticipantRole.MEMBER),
        ], ignore_conflicts=True)
        return t

    @staticmethod
    @transaction.atomic
    def create_group(creator: User, title: str, user_ids: Sequence[int]) -> Thread:
        validate_group_participants(user_ids)
        if not title or not title.strip():
            raise ValidationError("El título del grupo es requerido.")
        t = Thread.objects.create(type=ThreadType.GROUP, title=title.strip(), created_by=creator)
        parts = [ThreadParticipant(thread=t, user_id=uid, role=ParticipantRole.MEMBER) for uid in set(user_ids)]
        creator_in = any(uid == creator.id for uid in user_ids)
        if creator_in:
            for p in parts:
                if p.user_id == creator.id:
                    p.role = ParticipantRole.OWNER
        else:
            parts.append(ThreadParticipant(thread=t, user=creator, role=ParticipantRole.OWNER))
        ThreadParticipant.objects.bulk_create(parts, ignore_conflicts=True)
        return t

    @staticmethod
    @transaction.atomic
    def get_or_create_course_thread(creator: User, course_id: int, title: str | None = None) -> Thread:
        try:
            t = Thread.objects.get(type=ThreadType.COURSE, **{"course_id": course_id})
            return t
        except Exception:
            pass
        t = Thread.objects.create(type=ThreadType.COURSE, title=title or "", created_by=creator)
        with suppress(Exception):
            t.course_id = course_id
            t.save(update_fields=["course"])
        ThreadParticipant.objects.create(thread=t, user=creator, role=ParticipantRole.OWNER)
        return t

    @staticmethod
    @transaction.atomic
    def add_participants(actor: User, thread: Thread, user_ids: Sequence[int]) -> None:
        ensure_can_manage_thread(actor, thread)
        new_parts = []
        for uid in set(user_ids):
            if not ThreadParticipant.objects.filter(thread=thread, user_id=uid).exists():
                new_parts.append(ThreadParticipant(thread=thread, user_id=uid, role=ParticipantRole.MEMBER))
        if new_parts:
            ThreadParticipant.objects.bulk_create(new_parts, ignore_conflicts=True)

    @staticmethod
    @transaction.atomic
    def remove_participants(actor: User, thread: Thread, user_ids: Sequence[int]) -> None:
        ensure_can_manage_thread(actor, thread)
        ThreadParticipant.objects.filter(thread=thread, user_id__in=set(user_ids)).delete()
        if not ThreadParticipant.objects.filter(thread=thread, role=ParticipantRole.OWNER).exists():
            tp = ThreadParticipant.objects.filter(thread=thread).first()
            if tp:
                tp.role = ParticipantRole.OWNER
                tp.save(update_fields=["role"])

    @staticmethod
    @transaction.atomic
    def leave(thread: Thread, user: User) -> None:
        try:
            tp = ThreadParticipant.objects.get(thread=thread, user=user)
        except ThreadParticipant.DoesNotExist:
            return
        was_owner = tp.role == ParticipantRole.OWNER
        tp.delete()
        if was_owner and not ThreadParticipant.objects.filter(thread=thread, role=ParticipantRole.OWNER).exists():
            new_tp = ThreadParticipant.objects.filter(thread=thread).first()
            if new_tp:
                new_tp.role = ParticipantRole.OWNER
                new_tp.save(update_fields=["role"])

    @staticmethod
    @transaction.atomic
    def mute(thread: Thread, user: User, hours: int | None = 24) -> None:
        tp = ensure_user_in_thread(user, thread)
        from datetime import timedelta
        if hours is None or hours < 0:
            tp.muted_until = datetime.utcnow() + timedelta(days=365 * 100)
        else:
            tp.muted_until = datetime.utcnow() + timedelta(hours=int(hours))
        tp.save(update_fields=["muted_until"])

    @staticmethod
    @transaction.atomic
    def unmute(thread: Thread, user: User) -> None:
        tp = ensure_user_in_thread(user, thread)
        tp.muted_until = None
        tp.save(update_fields=["muted_until"])

    @staticmethod
    @transaction.atomic
    def archive(thread: Thread, user: User, archived: bool = True) -> None:
        tp = ensure_user_in_thread(user, thread)
        tp.archived = archived
        tp.save(update_fields=["archived"])

    @staticmethod
    @transaction.atomic
    def pin(thread: Thread, user: User, pinned: bool = True) -> None:
        tp = ensure_user_in_thread(user, thread)
        tp.pinned = pinned
        tp.save(update_fields=["pinned"])

    @staticmethod
    @transaction.atomic
    def rename(actor: User, thread: Thread, new_title: str) -> Thread:
        validate_thread_rename(thread, actor, new_title)
        thread.title = new_title.strip()
        thread.save(update_fields=["title"])
        return thread

    @staticmethod
    @transaction.atomic
    def change_role(actor: User, thread: Thread, target: User, new_role: str) -> None:
        validate_role_change(thread, actor, target, new_role)
        tp = ensure_user_in_thread(target, thread)
        tp.role = new_role
        tp.save(update_fields=["role"])


# =========================================================
# Message Service
# =========================================================
@dataclass
class AttachmentIn:
    file: Any
    filename: str | None = None
    content_type: str | None = None
    size: int | None = None


class MessageService:

    @staticmethod
    @transaction.atomic
    def send_text(sender: User, thread: Thread, body: str, attachments: list[AttachmentIn] | None = None) -> Message:
        validate_can_message(sender, thread)
        body = (body or "").strip()
        if not body and not attachments:
            raise ValidationError("El mensaje no puede estar vacío.")
        validate_attachments([a.file for a in (attachments or [])])

        msg = Message.objects.create(
            thread=thread, sender=sender,
            type=MessageType.TEXT, body=body, visibility=MessageVisibility.ACTIVE,
        )

        has_att = False
        for att in attachments or []:
            MessageAttachment.objects.create(
                message=msg,
                file=att.file,
                filename=att.filename or getattr(att.file, "name", "") or "",
                size=att.size or getattr(att.file, "size", 0) or 0,
                content_type=att.content_type or getattr(att.file, "content_type", "") or "",
            )
            has_att = True
        if has_att:
            Message.objects.filter(id=msg.id).update(has_attachments=True)

        recipient_ids = list(ThreadParticipant.objects.filter(thread=thread).exclude(user=sender).values_list("user_id", flat=True))
        receipts = [MessageReceipt(message=msg, user_id=uid, status=ReceiptStatus.DELIVERED) for uid in recipient_ids]
        if receipts:
            MessageReceipt.objects.bulk_create(receipts, ignore_conflicts=True)
            ThreadParticipant.objects.filter(thread=thread, user_id__in=recipient_ids).update(unread_count=F("unread_count") + 1)

        thread.touch_last_message()
        _emit_message_created(msg, recipient_ids)
        return msg

    @staticmethod
    @transaction.atomic
    def edit(sender: User, message: Message, new_body: str) -> Message:
        ensure_user_in_thread(sender, message.thread)
        if message.sender_id != sender.id:
            raise PermissionDenied("Sólo el autor puede editar su mensaje.")
        if message.visibility != MessageVisibility.ACTIVE:
            raise ValidationError("No se puede editar un mensaje eliminado/oculto.")
        new_body = (new_body or "").strip()
        if not new_body:
            raise ValidationError("El contenido no puede quedar vacío.")
        message.body = new_body
        message.edited_at = datetime.utcnow()
        message.save(update_fields=["body", "edited_at", "updated_at"])
        return message

    @staticmethod
    @transaction.atomic
    def soft_delete(actor: User, message: Message) -> Message:
        tp = ensure_user_in_thread(actor, message.thread)
        if not (actor.id == message.sender_id or tp.role in (ParticipantRole.ADMIN, ParticipantRole.OWNER)):
            raise PermissionDenied("No puedes eliminar este mensaje.")
        if message.visibility != MessageVisibility.ACTIVE:
            return message
        message.visibility = MessageVisibility.DELETED_SOFT
        message.save(update_fields=["visibility", "updated_at"])

        unread_user_ids = list(
            MessageReceipt.objects.filter(message=message, status=ReceiptStatus.DELIVERED).values_list("user_id", flat=True)
        )
        if unread_user_ids:
            ThreadParticipant.objects.filter(thread=message.thread, user_id__in=unread_user_ids).update(
                unread_count=F("unread_count") - 1
            )
        return message

    @staticmethod
    @transaction.atomic
    def restore(actor: User, message: Message) -> Message:
        tp = ensure_user_in_thread(actor, message.thread)
        if tp.role not in (ParticipantRole.ADMIN, ParticipantRole.OWNER) and actor.id != message.sender_id:
            raise PermissionDenied("No puedes restaurar este mensaje.")
        if message.visibility == MessageVisibility.ACTIVE:
            return message
        message.visibility = MessageVisibility.ACTIVE
        message.save(update_fields=["visibility", "updated_at"])
        return message


# =========================================================
# Receipt Service
# =========================================================
class ReceiptService:

    @staticmethod
    @transaction.atomic
    def mark_read_thread(user: User, thread: Thread, until_message_id: int | None = None) -> int:
        ensure_user_in_thread(user, thread)
        qs = MessageReceipt.objects.filter(
            user=user, message__thread=thread, status=ReceiptStatus.DELIVERED
        )
        if until_message_id:
            qs = qs.filter(message_id__lte=until_message_id)
        updated = qs.update(status=ReceiptStatus.READ)
        if updated > 0:
            tp = ThreadParticipant.objects.get(thread=thread, user=user)
            new_unread = max(0, tp.unread_count - updated)
            ThreadParticipant.objects.filter(id=tp.id).update(unread_count=new_unread, last_read_at=datetime.utcnow())
        return updated

    @staticmethod
    @transaction.atomic
    def mark_delivered(user: User, thread: Thread, message_ids: Iterable[int]) -> int:
        ensure_user_in_thread(user, thread)
        return MessageReceipt.objects.filter(user=user, message__thread=thread, message_id__in=list(message_ids)).update(
            status=ReceiptStatus.DELIVERED
        )


# =========================================================
# Draft Service
# =========================================================
class DraftService:
    @staticmethod
    @transaction.atomic
    def save(thread: Thread, user: User, body: str) -> Draft:
        ensure_user_in_thread(user, thread)
        draft, _ = Draft.objects.update_or_create(thread=thread, user=user, defaults={"body": body or ""})
        return draft

    @staticmethod
    @transaction.atomic
    def clear(thread: Thread, user: User) -> None:
        ensure_user_in_thread(user, thread)
        Draft.objects.filter(thread=thread, user=user).delete()

    @staticmethod
    def get(thread: Thread, user: User) -> Draft | None:
        try:
            return Draft.objects.get(thread=thread, user=user)
        except Draft.DoesNotExist:
            return None


# =========================================================
# Block Service
# =========================================================
class BlockService:
    @staticmethod
    @transaction.atomic
    def block(blocked_by: User, blocked_user: User, reason: str = "") -> Block:
        if blocked_by.id == blocked_user.id:
            raise ValidationError("No puedes bloquearte a ti mismo.")
        blk, _ = Block.objects.get_or_create(blocked_by=blocked_by, blocked_user=blocked_user, defaults={"reason": reason or ""})
        if reason and blk.reason != reason:
            blk.reason = reason
            blk.save(update_fields=["reason"])
        return blk

    @staticmethod
    @transaction.atomic
    def unblock(blocked_by: User, blocked_user: User) -> None:
        Block.objects.filter(blocked_by=blocked_by, blocked_user=blocked_user).delete()


# =========================================================
# Query helpers
# =========================================================
class QueryService:
    @staticmethod
    def threads_for_user(user: User, *, include_archived: bool = False, only_unread: bool = False):
        qs = Thread.objects.filter(participants__user=user).select_related("created_by").prefetch_related("participants")
        if not include_archived:
            qs = qs.filter(participants__user=user, participants__archived=False)
        if only_unread:
            qs = qs.filter(participants__user=user, participants__unread_count__gt=0)
        return qs.order_by(F("last_message_at").desc(nulls_last=True), "-id")

    @staticmethod
    def messages_in_thread(user: User, thread: Thread, *, since_id: int | None = None, with_deleted: bool = False):
        ensure_user_in_thread(user, thread)
        qs = thread.messages.select_related("sender").prefetch_related("attachments").order_by("-sent_at", "-id")
        if not with_deleted:
            qs = qs.exclude(visibility__in=[MessageVisibility.DELETED_SOFT])
        if since_id:
            qs = qs.filter(id__gt=since_id)
        return qs
