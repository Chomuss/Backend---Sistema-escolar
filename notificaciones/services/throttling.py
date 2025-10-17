from __future__ import annotations

from django.utils import timezone

from ..models import Notification

DEFAULT_LIMITS = {
    "WEB": 200,
    "EML": 50,
    "PSH": 120,
    "SMS": 30,
}
WINDOW_MINUTES = 60

def is_throttled(*, user_id: int, channel: str, max_per_window: int | None = None) -> bool:
    limit = max_per_window or DEFAULT_LIMITS.get(channel, 200)
    since = timezone.now() - timezone.timedelta(minutes=WINDOW_MINUTES)
    count = Notification.objects.filter(recipient_id=user_id, channel=channel, created_at__gte=since).count()
    return count >= limit
