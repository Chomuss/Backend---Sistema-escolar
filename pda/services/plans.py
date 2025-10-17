# apps/pda/services/plans.py
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction

from ..choices import PlanStatus
from ..models import PlanObjective, Referral, SupportPlan
from ..validators import (
    ensure_consent_if_required,
    ensure_single_active_plan,
    validate_objective_values,
    validate_plan_transition,
)


@transaction.atomic
def create_plan(
    *,
    referral: Referral,
    owner,
    status: str = PlanStatus.DRAFT,
    start_date=None,
    end_date=None,
    review_every_weeks: int = 8,
    accommodations=None,
    strategies=None,
    notes: str = "",
) -> SupportPlan:
    if status in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD):
        ensure_consent_if_required(referral, target_status=status)
        ensure_single_active_plan(referral)
    obj = SupportPlan.objects.create(
        referral=referral,
        owner=owner,
        status=status,
        start_date=start_date,
        end_date=end_date,
        review_every_weeks=review_every_weeks,
        accommodations=list(accommodations or []),
        strategies=list(strategies or []),
        notes=notes or "",
    )
    return obj


@transaction.atomic
def update_plan_status(*, plan: SupportPlan, new_status: str) -> SupportPlan:
    validate_plan_transition(plan.status, new_status)
    if new_status in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD):
        ensure_consent_if_required(plan.referral, target_status=new_status)
        ensure_single_active_plan(plan.referral, ignore_plan_id=plan.id)
    plan.status = new_status
    plan.save(update_fields=["status"])
    return plan


@transaction.atomic
def add_objective(
    *,
    plan: SupportPlan,
    title: str,
    domain: str,
    description: str = "",
    subject: str = "",
    teacher=None,
    baseline=None,
    target=None,
    metric_unit: str = "% / puntos / rúbrica",
) -> PlanObjective:
    if plan.status not in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD, PlanStatus.DRAFT):
        raise ValidationError("No se pueden agregar objetivos a un plan cerrado/cancelado.")
    obj = PlanObjective.objects.create(
        plan=plan,
        title=title,
        domain=domain,
        description=description or "",
        subject=subject or "",
        teacher=teacher,
        baseline=baseline,
        target=target,
        metric_unit=metric_unit or "",
    )
    validate_objective_values(obj)
    obj.save()
    return obj


@transaction.atomic
def update_objective(
    *,
    objective: PlanObjective,
    **fields,
) -> PlanObjective:
    for k, v in fields.items():
        setattr(objective, k, v)
    validate_objective_values(objective)
    objective.save()
    return objective
