from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from ..choices import FollowUpStatus
from ..models import Action, FollowUp
from ..validators import validate_action_compliance_change, validate_followup_transition

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


@transaction.atomic
def create_followup(*, observation, title: str, responsible: User | None, due_at=None, notes: str = "") -> FollowUp:
    return FollowUp.objects.create(
        observation=observation, title=title[:140], responsible=responsible, due_at=due_at, notes=notes
    )


@transaction.atomic
def set_followup_status(*, followup: FollowUp, new_status: str) -> FollowUp:
    validate_followup_transition(followup, new_status)
    followup.status = new_status
    if new_status == FollowUpStatus.CUMPLIDO:
        followup.completed_at = timezone.now()
    followup.save(update_fields=["status", "completed_at", "updated_at"])
    return followup


@transaction.atomic
def create_action(*, observation, type: str, responsible: User | None, description: str = "", due_at=None) -> Action:
    return Action.objects.create(
        observation=observation, type=type, responsible=responsible, description=description, due_at=due_at
    )


@transaction.atomic
def mark_action_compliance(*, action: Action, compliance: str) -> Action:
    validate_action_compliance_change(compliance)
    action.compliance = compliance
    action.fulfilled_at = timezone.now()
    action.save(update_fields=["compliance", "fulfilled_at", "updated_at"])
    return action
