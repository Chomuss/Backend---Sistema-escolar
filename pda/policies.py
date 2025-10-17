from __future__ import annotations

from django.conf import settings

_DEFAULTS = {
    # Agenda
    "DEFAULT_SESSION_DURATION_MIN": 45,
    "MIN_ADVANCE_MINUTES": 30,
    "MAX_DURATION_MIN": 180,
    "ALLOW_GROUP_SESSIONS_MAX_SIZE": 6,
    "CHECK_STUDENT_CONFLICTS": True,
    "CHECK_PROFESSIONAL_CONFLICTS": True,
    "CHECK_ROOM_CONFLICTS": True,

    # Consentimiento / acceso
    "REQUIRES_CONSENT_FOR_PLAN": True,
    "PDA_MANAGER_GROUPS": ("pda", "utp", "direccion"),
    "PDA_TEACHER_GROUPS": ("docentes", "profesores"),
    "PDA_GUARDIAN_GROUPS": ("apoderados",),
    "ALLOW_GUARDIAN_READ": False,
}

def get_policies() -> dict:
    """Permite override con settings.PDA_POLICIES."""
    return {**_DEFAULTS, **getattr(settings, "PDA_POLICIES", {})}
