from __future__ import annotations

import time

from ..choices import DeliveryOutcome
from ..models import DeliveryLog
from .base import BaseBackend, DeliveryResult


class WebBackend(BaseBackend):
    def send(self, notification):
        t0 = time.perf_counter()
        result = DeliveryResult(outcome=DeliveryOutcome.SUCCESS, meta={"channel": "WEB"})
        latency = int((time.perf_counter() - t0) * 1000)

        DeliveryLog.objects.create(
            notification=notification,
            backend="web",
            outcome=result.outcome,
            response_code="200",
            response_body="in-app",
            error=result.error,
            latency_ms=latency,
        )
        return result
