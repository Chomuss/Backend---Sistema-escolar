# apps/salas/policies.py
from __future__ import annotations

from django.conf import settings

_DEFAULTS = {
    "MIN_ADVANCE_MINUTES": 30,
    "MAX_DURATION_HOURS": 6,
    "REQUIRES_APPROVAL_OVER_HOURS": 2,
    "DEFAULT_CANCELLATION_WINDOW_MIN": 15,
    "MANAGER_GROUPS": ("utp", "direccion", "ti"),
    "RESERVER_GROUPS": ("docentes", "ti", "direccion"),
}

def get_policies() -> dict:
    return {**_DEFAULTS, **getattr(settings, "SALAS_POLICIES", {})}
