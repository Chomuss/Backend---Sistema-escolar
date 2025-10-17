from __future__ import annotations

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .choices import (
    RICH_CONTENT_CHANNELS,
    SEVERITY_IMPLY_PRIORITY,
    Channel,
    DeliveryOutcome,
    EventCategory,
    NotificationStatus,
    Priority,
    QuietPolicy,
    ReadState,
    SchedulePolicy,
    Severity,
    SubscriptionPref,
    TemplateFormat,
)

AUTH_USER_MODEL = settings.AUTH_USER_MODEL


# ======================================================
# Utilidades base
# ======================================================
def now_dt():
    return timezone.now()


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Topic
# ======================================================
class Topic(TimeStampedModel):
    name = models.CharField("Nombre", max_length=140)
    slug = models.SlugField("Slug", max_length=160, unique=True)

    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")

    class Meta:
        db_table = "notif_topic"
        verbose_name = "Tópico"
        verbose_name_plural = "Tópicos"
        indexes = [
            models.Index(fields=["slug"], name="ix_topic_slug"),
        ]

    def __str__(self) -> str:
        return self.name


# ======================================================
# Template
# ======================================================
class Template(TimeStampedModel):
    event_key = models.CharField("Clave de evento", max_length=120, db_index=True)
    category = models.CharField("Categoría", max_length=3, choices=EventCategory.choices, default=EventCategory.SISTEMA)
    channel = models.CharField("Canal", max_length=3, choices=Channel.choices)
    locale = models.CharField("Locale", max_length=12, default="es-CL")
    version = models.PositiveIntegerField(default=1)
    active = models.BooleanField(default=True)

    subject = models.CharField("Asunto/Título", max_length=180, blank=True, default="")
    body = models.TextField("Cuerpo/Plantilla")
    fmt = models.CharField("Formato", max_length=3, choices=TemplateFormat.choices, default=TemplateFormat.PLAIN)

    variables_declared = models.JSONField("Variables esperadas", default=dict, blank=True)
    meta = models.JSONField("Meta/Config", default=dict, blank=True)

    class Meta:
        db_table = "notif_template"
        verbose_name = "Plantilla de notificación"
        verbose_name_plural = "Plantillas de notificación"
        unique_together = (("event_key", "channel", "locale", "version"),)
        indexes = [
            models.Index(fields=["event_key", "channel"], name="ix_tpl_event_channel"),
            models.Index(fields=["active"], name="ix_tpl_active"),
        ]

    def __str__(self) -> str:
        return f"{self.event_key} [{self.channel}] v{self.version} ({self.locale})"

    def clean(self):
        if self.channel in RICH_CONTENT_CHANNELS and self.fmt not in {TemplateFormat.PLAIN, TemplateFormat.HTML, TemplateFormat.MARKDOWN}:
            raise ValidationError("Formato incompatible con canal enriquecido.")
        if self.channel not in RICH_CONTENT_CHANNELS and self.fmt == TemplateFormat.HTML:
            # PUSH/SMS no debieran usar HTML
            raise ValidationError("HTML no es válido para este canal.")
        if not self.body or not self.body.strip():
            raise ValidationError("La plantilla debe tener cuerpo.")


# ======================================================
# Preferencias del usuario
# ======================================================
class Subscription(TimeStampedModel):
    user = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_subscriptions")
    event_key = models.CharField("Clave de evento", max_length=120, db_index=True)
    channel = models.CharField("Canal", max_length=3, choices=Channel.choices)
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, null=True, blank=True, related_name="subscriptions")

    pref = models.CharField("Preferencia", max_length=3, choices=SubscriptionPref.choices, default=SubscriptionPref.ENABLED)
    quiet_policy = models.CharField("Silencio", max_length=3, choices=QuietPolicy.choices, default=QuietPolicy.RESPECT)
    muted_until = models.DateTimeField("Silenciado hasta", null=True, blank=True)

    extra = models.JSONField("Datos extra", default=dict, blank=True)

    class Meta:
        db_table = "notif_subscription"
        verbose_name = "Suscripción"
        verbose_name_plural = "Suscripciones"
        unique_together = (("user", "event_key", "channel", "topic"),)
        indexes = [
            models.Index(fields=["user", "event_key"], name="ix_sub_user_event"),
            models.Index(fields=["channel"], name="ix_sub_channel"),
            models.Index(fields=["muted_until"], name="ix_sub_muted_until"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.event_key}[{self.channel}]"

    @property
    def is_muted(self) -> bool:
        return bool(self.muted_until and self.muted_until > now_dt())


# ======================================================
# Notificacion
# ======================================================
class Notification(TimeStampedModel):
    recipient = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")

    event_key = models.CharField("Clave de evento", max_length=120, db_index=True)
    category = models.CharField("Categoría", max_length=3, choices=EventCategory.choices, default=EventCategory.SISTEMA)

    channel = models.CharField("Canal", max_length=3, choices=Channel.choices, default=Channel.WEB)
    status = models.CharField("Estado", max_length=3, choices=NotificationStatus.choices, default=NotificationStatus.PENDING)
    severity = models.CharField("Severidad", max_length=3, choices=Severity.choices, default=Severity.INFO)
    priority = models.IntegerField("Prioridad", choices=Priority.choices, default=Priority.NORMAL)

    template = models.ForeignKey(Template, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")

    subject_rendered = models.CharField("Asunto/Título renderizado", max_length=200, blank=True, default="")
    body_rendered = models.TextField("Cuerpo renderizado", blank=True, default="")
    payload = models.JSONField("Payload (JSON)", default=dict, blank=True)
    context = models.JSONField("Contexto (variables)", default=dict, blank=True)

    schedule_policy = models.CharField("Política de programación", max_length=4, choices=SchedulePolicy.choices, default=SchedulePolicy.ASAP)
    quiet_policy = models.CharField("Política de silencio", max_length=3, choices=QuietPolicy.choices, default=QuietPolicy.RESPECT)
    eta = models.DateTimeField("Enviar en/ETA", null=True, blank=True)

    read_state = models.CharField("Lectura (WEB)", max_length=3, choices=ReadState.choices, default=ReadState.UNREAD)
    read_at = models.DateTimeField("Leída en", null=True, blank=True)
    delivered_at = models.DateTimeField("Entregada en", null=True, blank=True)

    attempt_count = models.PositiveSmallIntegerField("Intentos", default=0)
    last_attempt_at = models.DateTimeField("Último intento", null=True, blank=True)
    throttle_key = models.CharField("Clave de throttle", max_length=160, blank=True, default="")

    meta = models.JSONField("Meta/Backend", default=dict, blank=True)

    class Meta:
        db_table = "notif_notification"
        verbose_name = "Notificación"
        verbose_name_plural = "Notificaciones"
        indexes = [
            models.Index(fields=["recipient", "status"], name="ix_notif_recipient_status"),
            models.Index(fields=["channel", "status"], name="ix_notif_channel_status"),
            models.Index(fields=["created_at"], name="ix_notif_created"),
            models.Index(fields=["eta"], name="ix_notif_eta"),
            models.Index(fields=["read_state"], name="ix_notif_readstate"),
            models.Index(fields=["event_key"], name="ix_notif_event"),
            models.Index(fields=["priority", "-created_at"], name="ix_notif_priority_created"),
        ]

    def __str__(self) -> str:
        return f"N#{self.id} {self.event_key} -> U{self.recipient_id} [{self.channel}] {self.status}"

    # ---------- Reglas de consistencia ----------
    def clean(self):
        implied = SEVERITY_IMPLY_PRIORITY.get(self.severity)
        if implied and self.priority < implied:
            self.priority = implied

        if self.channel in RICH_CONTENT_CHANNELS:
            if not (self.subject_rendered or self.body_rendered or self.payload):
                raise ValidationError("La notificación enriquecida requiere contenido renderizado (subject/body/payload).")
        if self.channel not in RICH_CONTENT_CHANNELS:
            if not (self.payload or self.body_rendered):
                raise ValidationError("La notificación requiere payload o cuerpo (canal no enriquecido).")

        if self.schedule_policy == SchedulePolicy.ASAP and self.eta:
            raise ValidationError("No se debe establecer ETA con política ASAP.")
        if self.schedule_policy in {SchedulePolicy.ETA, SchedulePolicy.WINDOW} and not self.eta:
            raise ValidationError("Debe indicar ETA si la política no es ASAP.")

    def mark_delivered(self):
        self.status = NotificationStatus.DELIVERED
        self.delivered_at = now_dt()
        self.save(update_fields=["status", "delivered_at", "updated_at"])

    def mark_read(self):
        self.read_state = ReadState.READ
        self.read_at = now_dt()
        if self.status not in {NotificationStatus.FAILED, NotificationStatus.CANCELED}:
            self.status = NotificationStatus.READ
        self.save(update_fields=["read_state", "read_at", "status", "updated_at"])


# ======================================================
# DeliveryLog (bitácora por intento)
# ======================================================
class DeliveryLog(TimeStampedModel):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="delivery_logs")
    backend = models.CharField("Backend", max_length=40)  # p.ej., 'web', 'email', 'push', 'sms'
    outcome = models.CharField("Resultado", max_length=3, choices=DeliveryOutcome.choices, default=DeliveryOutcome.SUCCESS)

    response_code = models.CharField("Código respuesta", max_length=40, blank=True, default="")
    response_body = models.TextField("Cuerpo respuesta", blank=True, default="")
    error = models.TextField("Error/Excepción", blank=True, default="")

    latency_ms = models.PositiveIntegerField("Latencia (ms)", default=0)

    class Meta:
        db_table = "notif_delivery_log"
        verbose_name = "Bitácora de entrega"
        verbose_name_plural = "Bitácoras de entrega"
        indexes = [
            models.Index(fields=["notification"], name="ix_dlv_notif"),
            models.Index(fields=["created_at"], name="ix_dlv_created"),
            models.Index(fields=["backend"], name="ix_dlv_backend"),
        ]

    def __str__(self) -> str:
        return f"DLV#{self.id} notif={self.notification_id} {self.backend} {self.outcome}"
