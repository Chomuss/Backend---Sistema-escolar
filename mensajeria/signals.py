# apps/mensajeria/signals.py
from __future__ import annotations

from contextlib import suppress

from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils.timezone import now

from .choices import (
    MessageVisibility,
    ParticipantRole,
    ReceiptStatus,
)
from .models import (
    Message,
    MessageAttachment,
    MessageReceipt,
    Thread,
    ThreadParticipant,
)


# =========================================================
# Helpers
# =========================================================
def _touch_thread_last_message(thread: Thread, at=None):
    with suppress(Exception):
        thread.last_message_at = at or now()
        thread.save(update_fields=["last_message_at"])


def _ensure_owner_exists(thread_id: int):
    qs = ThreadParticipant.objects.filter(thread_id=thread_id)
    if not qs.filter(role=ParticipantRole.OWNER).exists():
        tp = qs.first()
        if tp:
            tp.role = ParticipantRole.OWNER
            tp.save(update_fields=["role"])


# =========================================================
# MessageAttachment
# =========================================================
@receiver(post_save, sender=MessageAttachment)
def message_attachment_post_save(sender, instance: MessageAttachment, created, **kwargs):
    if created:
        Message.objects.filter(id=instance.message_id, has_attachments=False).update(has_attachments=True)


# =========================================================
# Message -> receipts + unread + last_message_at + soft-delete fix
# =========================================================
@receiver(post_save, sender=Message)
def message_post_save(sender, instance: Message, created, update_fields=None, **kwargs):

    if created:
        recipient_ids = list(
            ThreadParticipant.objects.filter(thread=instance.thread_id)
            .exclude(user_id=instance.sender_id)
            .values_list("user_id", flat=True)
        )

        if not MessageReceipt.objects.filter(message=instance).exists() and recipient_ids:
            recs = [MessageReceipt(message=instance, user_id=uid, status=ReceiptStatus.DELIVERED) for uid in recipient_ids]
            with suppress(Exception):
                MessageReceipt.objects.bulk_create(recs, ignore_conflicts=True)

            with suppress(Exception):
                ThreadParticipant.objects.filter(thread=instance.thread_id, user_id__in=recipient_ids)\
                    .update(unread_count=F("unread_count") + 1)

        _touch_thread_last_message(instance.thread, at=instance.sent_at)

    if (not created) and (
        update_fields is None or ("visibility" in (update_fields or []))
    ):
        if instance.visibility == MessageVisibility.DELETED_SOFT:
            unread_user_ids = list(
                MessageReceipt.objects.filter(message=instance, status=ReceiptStatus.DELIVERED)
                .values_list("user_id", flat=True)
            )
            if unread_user_ids:
                with suppress(Exception):
                    ThreadParticipant.objects.filter(thread=instance.thread_id, user_id__in=unread_user_ids)\
                        .update(unread_count=F("unread_count") - 1)


# =========================================================
# MessageReceipt -> capturar cambios de estado (DELIVERED -> READ)
# =========================================================
@receiver(pre_save, sender=MessageReceipt)
def message_receipt_pre_save(sender, instance: MessageReceipt, **kwargs):
    if instance.pk:
        with suppress(MessageReceipt.DoesNotExist):
            old = MessageReceipt.objects.get(pk=instance.pk)
            instance._old_status = old.status
    else:
        instance._old_status = None


@receiver(post_save, sender=MessageReceipt)
def message_receipt_post_save(sender, instance: MessageReceipt, created, **kwargs):
    old_status = getattr(instance, "_old_status", None)

    # Caso típico: update (no created) y pasó a READ
    if (not created) and old_status != ReceiptStatus.READ and instance.status == ReceiptStatus.READ:
        # Obtenemos el participante
        with suppress(ThreadParticipant.DoesNotExist, Exception):
            tp = ThreadParticipant.objects.get(thread=instance.message.thread_id, user_id=instance.user_id)
            # Restar 1 (sin bajar de 0)
            new_unread = max(0, tp.unread_count - 1)
            ThreadParticipant.objects.filter(id=tp.id).update(
                unread_count=new_unread,
                last_read_at=now()
            )


# =========================================================
# ThreadParticipant -> “paracaídas” para dueño
# =========================================================
@receiver(post_delete, sender=ThreadParticipant)
def thread_participant_post_delete(sender, instance: ThreadParticipant, **kwargs):
    _ensure_owner_exists(thread_id=instance.thread_id)
