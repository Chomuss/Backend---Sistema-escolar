from __future__ import annotations

import time

from ..choices import DeliveryOutcome
from ..models import DeliveryLog
from .base import BaseBackend, DeliveryResult


class PushBackend(BaseBackend):
    def send(self, notification):
        t0 = time.perf_counter()
        outcome = DeliveryOutcome.SUCCESS
        code, body, error = "200", "mock", ""
        latency = int((time.perf_counter() - t0) * 1000)
        DeliveryLog.objects.create(
            notification=notification,
            backend="push",
            outcome=outcome,
            response_code=code,
            response_body=body,
            error=error,
            latency_ms=latency,
        )
        return DeliveryResult(outcome=outcome, response_code=code, response_body=body, latency_ms=latency)
