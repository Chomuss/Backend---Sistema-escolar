# apps/pda/services/notifications.py
from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def _notify_many(event_key: str, recipients: Sequence, context: dict[str, Any]) -> None:
    try:
        from notificaciones.services.hooks import notify_many
        notify_many(event_key=event_key, recipients=recipients, context=context, dispatch_now=True)
    except Exception:
        pass

def notify_referral_event(event_key: str, *, recipients, referral) -> None:
    ctx = {
        "referral_id": referral.id,
        "student_id": referral.student_id,
        "status": referral.status,
        "priority": referral.priority,
    }
    _notify_many(event_key, recipients, ctx)

def notify_plan_event(event_key: str, *, recipients, plan) -> None:
    ctx = {
        "plan_id": plan.id,
        "referral_id": plan.referral_id,
        "student_id": plan.referral.student_id,
        "status": plan.status,
    }
    _notify_many(event_key, recipients, ctx)

def notify_session_event(event_key: str, *, recipients, session) -> None:
    ctx = {
        "session_id": session.id,
        "referral_id": session.referral_id,
        "student_id": session.referral.student_id,
        "status": session.status,
        "start": session.start.isoformat(),
        "end": session.end.isoformat(),
    }
    _notify_many(event_key, recipients, ctx)
