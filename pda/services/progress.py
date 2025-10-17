from __future__ import annotations

from collections import Counter
from typing import Any

from django.utils import timezone

from ..choices import (
    AttendanceMark,
    ObjectiveStatus,
    PlanStatus,
)
from ..models import PlanObjective, Referral, Session, SessionAttendance, SupportPlan


def plan_kpis(plan: SupportPlan) -> dict[str, Any]:
    """Indicadores de un PIA."""
    objs = plan.objectives.all()
    obj_counts = Counter(o.status for o in objs)

    sessions = plan.sessions.all()
    ses_counts = Counter(s.status for s in sessions)

    # asistencia (por marcaciones)
    att_qs = SessionAttendance.objects.filter(session__plan=plan)
    present = att_qs.filter(mark__in=(AttendanceMark.PRESENT, AttendanceMark.LATE, AttendanceMark.EXCUSED)).count()
    total = att_qs.count()
    attendance_rate = round((present / total) * 100, 2) if total else None

    return {
        "plan_id": plan.id,
        "status": plan.status,
        "objectives": {
            "total": objs.count(),
            "by_status": obj_counts,
            "achieved_ratio": round((obj_counts.get(ObjectiveStatus.ACHIEVED, 0) / max(1, objs.count())) * 100, 2) if objs else None,
        },
        "sessions": {
            "total": sessions.count(),
            "by_status": ses_counts,
            "next_session_at": sessions.filter(start__gte=timezone.now()).order_by("start").values_list("start", flat=True).first(),
        },
        "attendance_rate_percent": attendance_rate,
    }


def referral_kpis(referral: Referral) -> dict[str, Any]:
    """Indicadores a nivel de derivación."""
    plans = referral.plans.all()
    active = plans.filter(status__in=(PlanStatus.ACTIVE, PlanStatus.ON_HOLD)).count()
    sessions = referral.sessions.all()
    first_response_in_hours = None
    if referral.first_response_at:
        delta = referral.first_response_at - referral.referred_at
        first_response_in_hours = round(delta.total_seconds() / 3600, 2)
    return {
        "referral_id": referral.id,
        "active_plans": active,
        "total_plans": plans.count(),
        "total_sessions": sessions.count(),
        "first_response_hours": first_response_in_hours,
    }


def student_kpis(student_id: int) -> dict[str, Any]:
    """Indicadores consolidados por estudiante (todas sus derivaciones/planes)."""
    refs = Referral.objects.filter(student_id=student_id)
    plans = SupportPlan.objects.filter(referral__student_id=student_id)
    sessions = Session.objects.filter(referral__student_id=student_id)

    # tasa de asistencia global
    att = SessionAttendance.objects.filter(student_id=student_id)
    present = att.filter(mark__in=(AttendanceMark.PRESENT, AttendanceMark.LATE, AttendanceMark.EXCUSED)).count()
    total = att.count()
    attendance_rate = round((present / total) * 100, 2) if total else None

    # objetivos logrados
    objs = PlanObjective.objects.filter(plan__referral__student_id=student_id)
    achieved = objs.filter(status=ObjectiveStatus.ACHIEVED).count()

    return {
        "student_id": student_id,
        "referrals": refs.count(),
        "plans": plans.count(),
        "sessions": sessions.count(),
        "attendance_rate_percent": attendance_rate,
        "objectives_achieved": achieved,
    }
