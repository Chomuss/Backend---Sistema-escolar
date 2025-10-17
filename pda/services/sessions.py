# apps/pda/services/sessions.py
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ..choices import AttendanceMark, SessionStatus, SessionType
from ..models import Referral, Session, SessionAttendance, SupportPlan
from ..validators import (
    ensure_attendance_unique,
    validate_attendance_mark,
    validate_session_payload,
)


@transaction.atomic
def schedule_session(
    *,
    referral: Referral,
    plan: SupportPlan | None,
    professional,
    start,
    end,
    room=None,
    session_type: str = SessionType.INDIVIDUAL,
    objectives_ids: Iterable[int] | None = None,
    notes: str = "",
    materials: str = "",
    homework: str = "",
    expected_attendees_count: int | None = None,
) -> Session:
    validate_session_payload(
        referral=referral, plan=plan, professional=professional, room=room,
        start=start, end=end, session_type=session_type,
        expected_attendees_count=expected_attendees_count,
    )
    obj = Session.objects.create(
        referral=referral,
        plan=plan,
        professional=professional,
        start=start,
        end=end,
        room=room,
        type=session_type,
        status=SessionStatus.SCHEDULED,
        notes=notes or "",
        materials=materials or "",
        homework=homework or "",
    )
    if objectives_ids:
        from ..models import PlanObjective
        obj.objectives.set(PlanObjective.objects.filter(id__in=set(objectives_ids)))
    return obj


@transaction.atomic
def reschedule_session(
    *,
    session: Session,
    start,
    end,
    room=None,
    professional=None,
    session_type: str | None = None,
    expected_attendees_count: int | None = None,
) -> Session:
    professional = professional or session.professional
    room = room if room is not None else session.room
    session_type = session_type or session.type

    validate_session_payload(
        referral=session.referral, plan=session.plan, professional=professional, room=room,
        start=start, end=end, session_type=session_type,
        expected_attendees_count=expected_attendees_count,
        ignore_session_id=session.id,
    )
    session.start = start
    session.end = end
    session.room = room
    session.professional = professional
    session.type = session_type
    session.save()
    return session


@transaction.atomic
def cancel_session(*, session: Session, reason: str = "") -> Session:
    if session.status == SessionStatus.CANCELLED:
        return session
    if timezone.now() > session.start:
        # si ya inició o pasó, no cancelar (se podría marcar MISSED/EXCUSED)
        raise ValidationError("No se puede cancelar una sesión pasada. Actualice su estado (ausente/justificada).")
    session.status = SessionStatus.CANCELLED
    session.notes = (session.notes or "") + (f"\n[Cancelada] {reason}" if reason else "")
    session.save(update_fields=["status", "notes"])
    return session


@transaction.atomic
def set_attendance(*, session: Session, student, mark: str, notes: str = "", recorded_by=None) -> SessionAttendance:
    validate_attendance_mark(mark)
    ensure_attendance_unique(session, student.id, ignore_attendance_id=None)
    obj = SessionAttendance.objects.create(
        session=session, student=student, mark=mark, notes=notes or "", recorded_by=recorded_by
    )
    # actualizar estado sumario de la sesión (opcional, simple)
    if mark in (AttendanceMark.PRESENT, AttendanceMark.LATE):
        if session.status == SessionStatus.SCHEDULED:
            session.status = SessionStatus.ATTENDED if mark == AttendanceMark.PRESENT else SessionStatus.LATE
            session.save(update_fields=["status"])
    return obj


@transaction.atomic
def bulk_set_attendance(*, session: Session, items: Iterable[dict[str, Any]], recorded_by=None) -> int:
    """
    items: [{ "student": Student, "mark": "P/L/E/A", "notes": "..." }, ...]
    """
    count = 0
    for it in items or []:
        set_attendance(
            session=session,
            student=it["student"],
            mark=it.get("mark", AttendanceMark.PRESENT),
            notes=it.get("notes", ""),
            recorded_by=recorded_by,
        )
        count += 1
    return count
