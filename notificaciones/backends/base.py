from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..choices import DeliveryOutcome


@dataclass
class DeliveryResult:
    outcome: str = DeliveryOutcome.SUCCESS
    meta: dict[str, Any] | None = None
    response_code: str = ""
    response_body: str = ""
    error: str = ""
    latency_ms: int = 0

class BaseBackend:
    def send(self, notification):
        raise NotImplementedError
