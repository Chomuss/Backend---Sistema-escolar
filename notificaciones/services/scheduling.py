# apps/notificaciones/services/scheduling.py
from __future__ import annotations

from collections.abc import Iterable

from django.db.models import Q
from django.utils import timezone

from ..choices import NotificationStatus, SchedulePolicy
from ..models import Notification


def due_notifications() -> Iterable[Notification]:
    now = timezone.now()
    return Notification.objects.filter(
        Q(schedule_policy=SchedulePolicy.ASAP, status=NotificationStatus.PENDING) |
        Q(schedule_policy__in=[SchedulePolicy.ETA, SchedulePolicy.WINDOW], status=NotificationStatus.SCHEDULED, eta__lte=now)
    ).order_by("priority", "created_at")
