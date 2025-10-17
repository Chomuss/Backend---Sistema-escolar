# apps/pda/services/intake.py
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ..choices import ConsentStatus, ReferralStatus
from ..models import IntakeAssessment, Referral
from ..validators import validate_referral_transition


@transaction.atomic
def create_referral(
    *,
    student,
    course=None,
    referred_by,
    co_referred_by=None,
    priority="MED",
    reasons: Iterable[str] | None = None,
    other_reason: str = "",
    description: str = "",
    consent_status: str = ConsentStatus.NOT_REQUESTED,
    referred_at=None,
) -> Referral:
    obj = Referral.objects.create(
        student=student,
        course=course,
        referred_by=referred_by,
        co_referred_by=co_referred_by,
        priority=priority,
        reasons=list(reasons or []),
        other_reason=other_reason or "",
        description=description or "",
        consent_status=consent_status,
        referred_at=referred_at or timezone.now(),
    )
    return obj


@transaction.atomic
def update_referral_status(*, referral: Referral, new_status: str) -> Referral:
    validate_referral_transition(referral.status, new_status)
    referral.status = new_status
    # primera respuesta
    if new_status != ReferralStatus.NEW and not referral.first_response_at:
        referral.first_response_at = timezone.now()
    referral.save(update_fields=["status", "first_response_at", "updated_at"])
    return referral


@transaction.atomic
def record_intake(
    *,
    referral: Referral,
    assessed_by,
    screening_date=None,
    instruments: dict[str, Any] | None = None,
    findings: str = "",
    agreements: str = "",
    consent_status: str | None = None,
    consent_document=None,
    consent_guardian_name: str = "",
) -> IntakeAssessment:
    if referral.status == ReferralStatus.CANCELLED:
        raise ValidationError("La derivación está cancelada.")
    # crear o actualizar (one-to-one)
    obj, created = IntakeAssessment.objects.get_or_create(
        referral=referral,
        defaults=dict(
            assessed_by=assessed_by,
            screening_date=screening_date or timezone.now(),
            instruments=instruments or {},
            findings=findings or "",
            agreements=agreements or "",
            consent_status=consent_status or referral.consent_status,
            consent_document=consent_document,
            consent_guardian_name=consent_guardian_name or "",
        ),
    )
    if not created:
        obj.assessed_by = assessed_by or obj.assessed_by
        if screening_date:
            obj.screening_date = screening_date
        if instruments is not None:
            obj.instruments = instruments
        obj.findings = findings or obj.findings
        obj.agreements = agreements or obj.agreements
        if consent_status is not None:
            obj.consent_status = consent_status
            # sincroniza estado base
            referral.consent_status = consent_status
            referral.consent_at = timezone.now()
            referral.save(update_fields=["consent_status", "consent_at"])
        if consent_document is not None:
            obj.consent_document = consent_document
        obj.consent_guardian_name = consent_guardian_name or obj.consent_guardian_name
        obj.save()
    return obj
