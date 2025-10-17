from __future__ import annotations

from collections.abc import Sequence
from importlib import import_module

from django.conf import settings
from django.utils import timezone

from ..choices import (
    Channel,
    DeliveryOutcome,
    NotificationStatus,
    QuietPolicy,
)
from ..models import Notification, Subscription
from .throttling import is_throttled

BACKEND_MAP = getattr(settings, "NOTIF_BACKENDS", {
    "WEB": "notificaciones.backends.web_backend.WebBackend",
})

SILENT_HOURS = getattr(settings, "NOTIF_SILENT_HOURS", {"start": 22, "end": 7})  # 22:00-07:00

def _is_silent_hours(now=None) -> bool:
    now = now or timezone.localtime()
    start = int(SILENT_HOURS.get("start", 22))
    end = int(SILENT_HOURS.get("end", 7))
    if start < end:
        return start <= now.hour < end
    return now.hour >= start or now.hour < end

def _load_backend(channel: str):
    path = BACKEND_MAP.get(channel)
    if not path:
        return None
    mod_name, cls_name = path.rsplit(".", 1)
    mod = import_module(mod_name)
    return getattr(mod, cls_name)

class NotificationDispatcher:
    @staticmethod
    def _should_skip_by_subscription(n: Notification) -> bool:
        qs = Subscription.objects.filter(user=n.recipient, event_key=n.event_key, channel=n.channel)
        if n.topic_id:
            qs = qs.filter(topic_id=n.topic_id)
        sub = qs.first()
        if sub and sub.pref.startswith("DIS"):
            return True
        if sub and sub.muted_until and sub.muted_until > timezone.now():
            return True
        return False

    @staticmethod
    def dispatch_notifications(notifs: Sequence[Notification]) -> None:
        for n in notifs:
            NotificationDispatcher.dispatch_one(n)

    @staticmethod
    def dispatch_one(n: Notification) -> None:
        if n.quiet_policy != QuietPolicy.FORCE and _is_silent_hours() and n.channel != Channel.WEB:
            n.status = NotificationStatus.SCHEDULED
            n.eta = (timezone.now() + timezone.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
            n.save(update_fields=["status", "eta", "updated_at"])
            return

        if NotificationDispatcher._should_skip_by_subscription(n):
            n.status = NotificationStatus.CANCELED
            n.save(update_fields=["status", "updated_at"])
            return

        if is_throttled(user_id=n.recipient_id, channel=n.channel):
            n.status = NotificationStatus.THROTTLED
            n.save(update_fields=["status", "updated_at"])
            return

        backend_cls = _load_backend(n.channel)
        if not backend_cls:
            n.status = NotificationStatus.FAILED
            meta = dict(n.meta or {})
            meta["error"] = "Backend no configurado"
            n.meta = meta
            n.save(update_fields=["status", "meta", "updated_at"])
            return

        backend = backend_cls()
        try:
            result = backend.send(n) 
            if result.outcome in {DeliveryOutcome.SUCCESS}:
                n.status = NotificationStatus.DELIVERED
                n.delivered_at = timezone.now()
            else:
                n.status = NotificationStatus.FAILED
            meta = dict(n.meta or {})
            meta.update(getattr(result, "meta", {}) or {})
            n.meta = meta
            n.last_attempt_at = timezone.now()
            n.attempt_count = (n.attempt_count or 0) + 1
            n.save(update_fields=["status", "delivered_at", "last_attempt_at", "attempt_count", "meta", "updated_at"])
        except Exception as ex:
            n.status = NotificationStatus.FAILED
            meta = dict(n.meta or {})
            meta["exception"] = str(ex)
            n.meta = meta
            n.last_attempt_at = timezone.now()
            n.attempt_count = (n.attempt_count or 0) + 1
            n.save(update_fields=["status", "last_attempt_at", "attempt_count", "meta", "updated_at"])
