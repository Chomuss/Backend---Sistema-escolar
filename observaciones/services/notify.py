# apps/observaciones/services/notify.py
from __future__ import annotations

from collections.abc import Sequence

from notificaciones.services.hooks import notify_many

from ..models import FollowUp, Observation


def notify_new_observation(obs: Observation, recipients: Sequence) -> None:
    ctx = {
        "observation_id": obs.id,
        "student_id": getattr(obs.student, "id", None),
        "title": obs.title,
        "type": obs.get_type_display(),
        "severity": obs.get_severity_display(),
    }
    notify_many(
        event_key="observaciones.registro_nuevo",
        recipients=list(recipients),
        context=ctx,
        dispatch_now=True,
    )

def notify_followup_due(fup: FollowUp, recipients: Sequence) -> None:
    ctx = {
        "observation_id": fup.observation_id,
        "followup_id": fup.id,
        "title": fup.title,
        "due_at": fup.due_at.isoformat() if fup.due_at else None,
    }
    notify_many(
        event_key="observaciones.seguimiento_vencido",
        recipients=list(recipients),
        context=ctx,
        dispatch_now=True,
    )

def notify_shared_with_guardians(obs: Observation, recipients: Sequence) -> None:
    ctx = {
        "observation_id": obs.id,
        "title": obs.title,
        "shared_at": obs.last_shared_at.isoformat() if obs.last_shared_at else None,
    }
    notify_many(
        event_key="observaciones.compartida_apoderado",
        recipients=list(recipients),
        context=ctx,
        dispatch_now=True,
    )
