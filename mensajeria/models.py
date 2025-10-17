from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .choices import (
    MessageType,
    MessageVisibility,
    MuteDuration,
    ParticipantRole,
    ReceiptStatus,
    SystemEvent,
    ThreadType,
)

AUTH_USER_MODEL = settings.AUTH_USER_MODEL


# ======================================================
# Base
# ======================================================
def now_dt():
    return timezone.now()

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)
    class Meta:
        abstract = True


# ======================================================
# Thread / Conversación
# ======================================================
class Thread(TimeStampedModel):
    type = models.CharField("Tipo de hilo", max_length=3, choices=ThreadType.choices, default=ThreadType.DIRECT)
    title = models.CharField("Título", max_length=140, blank=True, default="", help_text="Para grupos o difusión.")
    created_by = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="threads_created")
    course = models.ForeignKey("academico.Course", on_delete=models.PROTECT, null=True, blank=True, related_name="message_threads")
    last_message_at = models.DateTimeField("Último mensaje en", null=True, blank=True, db_index=True)

    class Meta:
        db_table = "msg_thread"
        verbose_name = "Hilo"
        verbose_name_plural = "Hilos"
        indexes = [
            models.Index(fields=["type"], name="ix_thread_type"),
            models.Index(fields=["last_message_at"], name="ix_thread_lastmsg"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["course"], name="uq_thread_course", condition=models.Q(type=ThreadType.COURSE)),
        ]

    def __str__(self):
        base = self.get_type_display()
        return f"[{base}] {self.title or f'Hilo #{self.pk}'}"

    @property
    def participants_count(self) -> int:
        return self.participants.count()

    def touch_last_message(self, at: datetime | None = None):
        self.last_message_at = at or now_dt()
        self.save(update_fields=["last_message_at", "updated_at"])


class ThreadParticipant(TimeStampedModel):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="thread_participations")
    role = models.CharField("Rol", max_length=3, choices=ParticipantRole.choices, default=ParticipantRole.MEMBER)

    muted_until = models.DateTimeField("Silenciado hasta", null=True, blank=True)
    archived = models.BooleanField("Archivado", default=False)
    pinned = models.BooleanField("Fijado", default=False)

    unread_count = models.PositiveIntegerField("No leídos", default=0)
    last_read_at = models.DateTimeField("Última lectura", null=True, blank=True)

    class Meta:
        db_table = "msg_thread_participant"
        verbose_name = "Participante de hilo"
        verbose_name_plural = "Participantes de hilo"
        unique_together = (("thread", "user"),)
        indexes = [
            models.Index(fields=["user"], name="ix_part_user"),
            models.Index(fields=["thread"], name="ix_part_thread"),
            models.Index(fields=["archived"], name="ix_part_arch"),
            models.Index(fields=["pinned"], name="ix_part_pin"),
        ]

    def __str__(self):
        return f"{self.user_id} @ {self.thread_id}"

    @property
    def is_muted(self) -> bool:
        return bool(self.muted_until and self.muted_until > now_dt())

    def mute(self, duration: int | MuteDuration):
        if duration == MuteDuration.FOREVER:
            # 100 años como “indefinido”
            self.muted_until = now_dt() + timedelta(days=365 * 100)
        else:
            hours = int(duration)
            self.muted_until = now_dt() + timedelta(hours=hours)
        self.save(update_fields=["muted_until", "updated_at"])

    def unmute(self):
        self.muted_until = None
        self.save(update_fields=["muted_until", "updated_at"])


# ======================================================
# Mensajes
# ======================================================
class Message(TimeStampedModel):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="messages_sent")
    type = models.CharField("Tipo", max_length=3, choices=MessageType.choices, default=MessageType.TEXT)
    visibility = models.CharField("Visibilidad", max_length=3, choices=MessageVisibility.choices, default=MessageVisibility.ACTIVE)
    body = models.TextField("Contenido", blank=True, default="")
    has_attachments = models.BooleanField("Con adjuntos", default=False)
    system_event = models.CharField("Evento de sistema", max_length=3, choices=SystemEvent.choices, null=True, blank=True)

    sent_at = models.DateTimeField("Enviado en", auto_now_add=True, db_index=True)
    edited_at = models.DateTimeField("Editado en", null=True, blank=True)

    class Meta:
        db_table = "msg_message"
        verbose_name = "Mensaje"
        verbose_name_plural = "Mensajes"
        ordering = ("-sent_at",)
        indexes = [
            models.Index(fields=["thread", "-sent_at"], name="ix_msg_thread_date"),
            models.Index(fields=["visibility"], name="ix_msg_visibility"),
            models.Index(fields=["type"], name="ix_msg_type"),
        ]
        constraints = [
            models.CheckConstraint(
                name="ck_msg_text_requires_body",
                check=~(models.Q(type=MessageType.TEXT) & models.Q(body=""))
            ),
        ]

    def __str__(self):
        return f"Msg#{self.pk} in T{self.thread_id} by U{self.sender_id}"

    def clean(self):
        if self.type == MessageType.TEXT and not self.body.strip():
            raise ValidationError("El mensaje de texto no puede estar vacío.")
        if self.type == MessageType.SYSTEM and not self.system_event:
            raise ValidationError("Los mensajes de sistema requieren 'system_event'.")
        return super().clean()


class MessageAttachment(TimeStampedModel):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="mensajeria/%Y/%m/")
    filename = models.CharField("Nombre archivo", max_length=160, blank=True, default="")
    size = models.BigIntegerField("Tamaño (bytes)", default=0)
    content_type = models.CharField("Content-Type", max_length=80, blank=True, default="")

    class Meta:
        db_table = "msg_attachment"
        verbose_name = "Adjunto"
        verbose_name_plural = "Adjuntos"
        indexes = [
            models.Index(fields=["message"], name="ix_att_msg"),
        ]

    def __str__(self):
        return self.filename or self.file.name


# ======================================================
# Recibos (entrega/lectura)
# ======================================================
class MessageReceipt(TimeStampedModel):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="receipts")
    user = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="message_receipts")
    status = models.CharField("Estado", max_length=3, choices=ReceiptStatus.choices, default=ReceiptStatus.DELIVERED)
    timestamp = models.DateTimeField("Registrado en", auto_now_add=True)

    class Meta:
        db_table = "msg_receipt"
        verbose_name = "Recibo"
        verbose_name_plural = "Recibos"
        unique_together = (("message", "user"),)
        indexes = [
            models.Index(fields=["message"], name="ix_rec_msg"),
            models.Index(fields=["user"], name="ix_rec_user"),
            models.Index(fields=["status"], name="ix_rec_status"),
        ]

    def __str__(self):
        return f"R#{self.pk} msg={self.message_id} user={self.user_id} {self.status}"


# ======================================================
# Bloqueos entre usuarios
# ======================================================
class Block(TimeStampedModel):
    blocked_by = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_created")
    blocked_user = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_received")
    reason = models.CharField("Motivo", max_length=200, blank=True, default="")

    class Meta:
        db_table = "msg_block"
        verbose_name = "Bloqueo"
        verbose_name_plural = "Bloqueos"
        unique_together = (("blocked_by", "blocked_user"),)
        indexes = [
            models.Index(fields=["blocked_by"], name="ix_block_by"),
            models.Index(fields=["blocked_user"], name="ix_block_user"),
        ]

    def __str__(self):
        return f"{self.blocked_by_id} bloqueó a {self.blocked_user_id}"


# ======================================================
# Borradores por hilo/usuario
# ======================================================
class Draft(TimeStampedModel):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="drafts")
    user = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="drafts")
    body = models.TextField("Borrador", blank=True, default="")

    class Meta:
        db_table = "msg_draft"
        verbose_name = "Borrador"
        verbose_name_plural = "Borradores"
        unique_together = (("thread", "user"),)
        indexes = [
            models.Index(fields=["thread", "user"], name="ix_draft_thread_user"),
        ]

    def __str__(self):
        return f"Draft U{self.user_id} T{self.thread_id}"


# ======================================================
# Reglas mínimas de consistencia
# ======================================================
def validate_thread_participants_business_rules(thread: Thread):
    return True
