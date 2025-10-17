from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from ..choices import (
    NotificationStatus,
    Priority,
    QuietPolicy,
    SchedulePolicy,
    Severity,
    TemplateFormat,
)
from ..models import Notification, Template, Topic
from .registry import registry
from .renderers import render_body, render_json

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User
else:
    User = get_user_model()

DEFAULT_LOCALE = getattr(settings, "LANGUAGE_CODE", "es-CL")

class NotificationBuilder:
    @staticmethod
    def _select_template(event_key: str, channel: str, locale: str = DEFAULT_LOCALE) -> Template | None:
        qs = Template.objects.filter(event_key=event_key, channel=channel, locale=locale, active=True).order_by("-version")
        return qs.first()

    @staticmethod
    @transaction.atomic
    def build_for_user(
        *,
        recipient: User,
        event_key: str,
        context: dict[str, Any],
        channel: str,
        topic: Topic | None = None,
        severity: str = Severity.INFO,
        priority: int = Priority.NORMAL,
        schedule_policy: str = SchedulePolicy.ASAP,
        quiet_policy: str = QuietPolicy.RESPECT,
        eta=None,
        locale: str = DEFAULT_LOCALE,
    ) -> Notification:
        tpl = NotificationBuilder._select_template(event_key, channel, locale)

        subject = ""
        body = ""
        payload: dict[str, Any] = {}
        if tpl:
            # Render body según formato
            if tpl.fmt == TemplateFormat.JSON:
                payload = render_json(tpl.body, context)
            else:
                body = render_body(tpl.fmt, tpl.body, context)
            subject = tpl.subject.format(**{k: ("" if v is None else str(v)) for k, v in context.items()}) if tpl.subject else ""

        notif = Notification.objects.create(
            recipient=recipient,
            topic=topic,
            event_key=event_key,
            category=registry.get(event_key).category if registry.get(event_key) else "",
            channel=channel,
            status=NotificationStatus.PENDING if schedule_policy == SchedulePolicy.ASAP else NotificationStatus.SCHEDULED,
            severity=severity,
            priority=priority,
            template=tpl,
            subject_rendered=subject,
            body_rendered=body,
            payload=payload,
            context=context,
            schedule_policy=schedule_policy,
            quiet_policy=quiet_policy,
            eta=eta,
        )
        return notif

    @staticmethod
    @transaction.atomic
    def build_for_users(
        *,
        recipients: Sequence[User],
        event_key: str,
        context: dict[str, Any],
        channels: Sequence[str],
        topic: Topic | None = None,
        severity: str = Severity.INFO,
        priority: int = Priority.NORMAL,
        schedule_policy: str = SchedulePolicy.ASAP,
        quiet_policy: str = QuietPolicy.RESPECT,
        eta=None,
        locale: str = DEFAULT_LOCALE,
    ) -> Sequence[Notification]:
        notifs: list[Notification] = []
        for user in recipients:
            for ch in channels:
                n = NotificationBuilder.build_for_user(
                    recipient=user, event_key=event_key, context=context, channel=ch,
                    topic=topic, severity=severity, priority=priority,
                    schedule_policy=schedule_policy, quiet_policy=quiet_policy, eta=eta, locale=locale,
                )
                notifs.append(n)
        return notifs
