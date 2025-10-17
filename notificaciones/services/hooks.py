from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.contrib.auth import get_user_model

from ..choices import Channel, Priority, QuietPolicy, SchedulePolicy, Severity
from ..models import Notification, Topic
from .builder import NotificationBuilder
from .dispatcher import NotificationDispatcher
from .registry import registry

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()

DEFAULT_CHANNELS = getattr(settings, "NOTIF_DEFAULT_CHANNELS", [Channel.WEB])

def notify(
    *,
    event_key: str,
    recipient: User,
    context: dict[str, Any],
    channels: Sequence[str] | None = None,
    topic: Topic | None = None,
    severity: str = Severity.INFO,
    priority: int = Priority.NORMAL,
    schedule_policy: str = SchedulePolicy.ASAP,
    quiet_policy: str = QuietPolicy.RESPECT,
    eta=None,
    dispatch_now: bool = True,
) -> Sequence[Notification]:
    ev = registry.get(event_key)
    chans = list(channels or (ev.default_channels if ev else DEFAULT_CHANNELS))
    notifs = NotificationBuilder.build_for_users(
        recipients=[recipient],
        event_key=event_key,
        context=context,
        channels=chans,
        topic=topic,
        severity=severity,
        priority=priority,
        schedule_policy=schedule_policy,
        quiet_policy=quiet_policy,
        eta=eta,
    )
    if dispatch_now:
        NotificationDispatcher.dispatch_notifications(notifs)
    return notifs

def notify_many(
    *,
    event_key: str,
    recipients: Sequence[User],
    context: dict[str, Any],
    channels: Sequence[str] | None = None,
    topic: Topic | None = None,
    severity: str = Severity.INFO,
    priority: int = Priority.NORMAL,
    schedule_policy: str = SchedulePolicy.ASAP,
    quiet_policy: str = QuietPolicy.RESPECT,
    eta=None,
    dispatch_now: bool = False,
) -> Sequence[Notification]:
    ev = registry.get(event_key)
    chans = list(channels or (ev.default_channels if ev else DEFAULT_CHANNELS))
    notifs = NotificationBuilder.build_for_users(
        recipients=recipients,
        event_key=event_key,
        context=context,
        channels=chans,
        topic=topic,
        severity=severity,
        priority=priority,
        schedule_policy=schedule_policy,
        quiet_policy=quiet_policy,
        eta=eta,
    )
    if dispatch_now:
        NotificationDispatcher.dispatch_notifications(notifs)
    return notifs
