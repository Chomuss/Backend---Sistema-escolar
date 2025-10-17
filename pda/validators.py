# apps/pda/validators.py
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .choices import (
    CONSENT_REQUIRED_STATES,
    AttendanceMark,
    PlanStatus,
    ReferralStatus,
    SessionType,
)
from .models import (
    PlanObjective,
    Referral,
    Session,
    SessionAttendance,
    SupportPlan,
)
from .policies import get_policies


# =========================
# Utilidades de tiempo/overlaps
# =========================
def _overlap_q(start_field: str, end_field: str, start, end) -> Q:
    # (start < existing_end) & (end > existing_start)
    return Q(**{f"{start_field}__lt": end}) & Q(**{f"{end_field}__gt": start})


def validate_time_range(start, end, *, label: str = "rango") -> None:
    if not start or not end:
        raise ValidationError(f"Debe indicar inicio y término del {label}.")
    if end <= start:
        raise ValidationError(f"El término debe ser posterior al inicio del {label}.")


# =========================
# Reglas Referral
# =========================
_ALLOWED_REFERRAL_TRANSITIONS = {
    ReferralStatus.NEW: {ReferralStatus.UNDER_REVIEW, ReferralStatus.CANCELLED},
    ReferralStatus.UNDER_REVIEW: {ReferralStatus.ACCEPTED, ReferralStatus.REJECTED, ReferralStatus.CANCELLED},
    ReferralStatus.ACCEPTED: {ReferralStatus.CANCELLED},  # usualmente ya deriva a PIA
    ReferralStatus.REJECTED: set(),
    ReferralStatus.CANCELLED: set(),
}

def validate_referral_transition(current: str, new: str) -> None:
    allowed = _ALLOWED_REFERRAL_TRANSITIONS.get(current, set())
    if new not in allowed and new != current:
        raise ValidationError(f"Transición de derivación inválida: {current} → {new}.")


# =========================
# Reglas Plan (PIA)
# =========================
_ALLOWED_PLAN_TRANSITIONS = {
    PlanStatus.DRAFT: {PlanStatus.ACTIVE, PlanStatus.CANCELLED},
    PlanStatus.ACTIVE: {PlanStatus.ON_HOLD, PlanStatus.COMPLETED, PlanStatus.DROPPED, PlanStatus.CANCELLED},
    PlanStatus.ON_HOLD: {PlanStatus.ACTIVE, PlanStatus.CANCELLED},
    PlanStatus.COMPLETED: set(),
    PlanStatus.DROPPED: set(),
    PlanStatus.CANCELLED: set(),
}

def validate_plan_transition(current: str, new: str) -> None:
    allowed = _ALLOWED_PLAN_TRANSITIONS.get(current, set())
    if new not in allowed and new != current:
        raise ValidationError(f"Transición de plan inválida: {current} → {new}.")

def ensure_single_active_plan(referral: Referral, *, ignore_plan_id: int | None = None) -> None:
    active = SupportPlan.objects.filter(
        referral=referral,
        status__in=[PlanStatus.ACTIVE, PlanStatus.ON_HOLD]
    )
    if ignore_plan_id:
        active = active.exclude(id=ignore_plan_id)
    if active.exists():
        raise ValidationError("Ya existe un PIA activo/pausado para este estudiante.")

def ensure_consent_if_required(referral: Referral, *, target_status: str) -> None:
    pol = get_policies()
    if bool(pol.get("REQUIRES_CONSENT_FOR_PLAN", True)) and target_status in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD):
        if referral.consent_status not in CONSENT_REQUIRED_STATES:
            raise ValidationError("Se requiere consentimiento del apoderado para activar/pausar el PIA.")


# =========================
# Reglas Objective
# =========================
def validate_objective_values(obj: PlanObjective) -> None:
    # Si la unidad parece ser %, acotar 0..100
    unit = (obj.metric_unit or "").strip().lower()
    if "%" in unit or "porc" in unit:
        for field in ("baseline", "target", "progress_percent"):
            val = getattr(obj, field, None)
            if val is not None and (val < 0 or val > 100):
                raise ValidationError(f"{field} debe estar entre 0 y 100.")


# =========================
# Reglas Session (agenda)
# =========================
def _pol() -> dict:
    return {
        "DEFAULT_SESSION_DURATION_MIN": 45,
        "MIN_ADVANCE_MINUTES": 30,
        "MAX_DURATION_MIN": 180,
        "ALLOW_GROUP_SESSIONS_MAX_SIZE": 6,
        "CHECK_STUDENT_CONFLICTS": True,
        "CHECK_PROFESSIONAL_CONFLICTS": True,
        "CHECK_ROOM_CONFLICTS": True,
        **get_policies(),
    }

def validate_session_time_policy(start, end) -> None:
    validate_time_range(start, end, label="de la sesión")
    pol = _pol()
    # Anticipación mínima
    mins = int(pol["MIN_ADVANCE_MINUTES"])
    if mins > 0 and start < timezone.now() + timezone.timedelta(minutes=mins):
        raise ValidationError(f"Debe agendar con al menos {mins} minutos de anticipación.")
    # Duración máxima
    max_m = int(pol["MAX_DURATION_MIN"])
    dur = (end - start).total_seconds() / 60.0
    if max_m > 0 and dur > max_m:
        raise ValidationError(f"La duración máxima de una sesión es {max_m} minutos.")

def ensure_room_is_available_if_any(room, start, end, *, ignore_session_id: int | None = None) -> None:
    if not room:
        return
    if not _pol().get("CHECK_ROOM_CONFLICTS", True):
        return
    # Reutiliza validador de salas si está instalado
    try:
        from salas.validators import ensure_room_is_available as _ensure
        _ensure(room, start, end, ignore_reservation_id=None)
    except Exception:
        # fallback: verificar con sesiones PDA que usan esa sala
        qs = Session.objects.filter(room=room).filter(_overlap_q("start", "end", start, end))
        if ignore_session_id:
            qs = qs.exclude(id=ignore_session_id)
        if qs.exists():
            raise ValidationError("La sala ya está ocupada por otra sesión en ese rango.")

def ensure_professional_is_free(professional, start, end, *, ignore_session_id: int | None = None) -> None:
    if not professional or not _pol().get("CHECK_PROFESSIONAL_CONFLICTS", True):
        return
    qs = Session.objects.filter(professional=professional).filter(_overlap_q("start", "end", start, end))
    if ignore_session_id:
        qs = qs.exclude(id=ignore_session_id)
    if qs.exists():
        raise ValidationError("El profesional ya tiene otra sesión en ese rango.")

def ensure_student_is_free(student, start, end, *, ignore_session_id: int | None = None) -> None:
    if not student or not _pol().get("CHECK_STUDENT_CONFLICTS", True):
        return
    # Choques por participación en otras sesiones (a través de asistencias)
    qs = SessionAttendance.objects.filter(student=student).select_related("session") \
        .filter(session__start__lt=end, session__end__gt=start)
    if ignore_session_id:
        qs = qs.exclude(session_id=ignore_session_id)
    if qs.exists():
        raise ValidationError("El estudiante ya tiene otra sesión/agendamiento en ese rango.")

def validate_group_size(session_type: str, attendees_count: int) -> None:
    if session_type != SessionType.SMALL_GROUP:
        return
    limit = int(_pol()["ALLOW_GROUP_SESSIONS_MAX_SIZE"])
    if limit > 0 and attendees_count > limit:
        raise ValidationError(f"El tamaño máximo permitido para sesiones grupales es {limit}.")


# =========================
# Validación integral de sesión
# =========================
def validate_session_payload(
    *,
    referral: Referral,
    plan: SupportPlan | None,
    professional,
    room,
    start,
    end,
    session_type: str,
    expected_attendees_count: int | None = None,
    ignore_session_id: int | None = None,
) -> None:
    if plan and plan.referral_id != referral.id:
        raise ValidationError("El PIA indicado no corresponde a la derivación.")
    if plan and plan.status not in (PlanStatus.ACTIVE, PlanStatus.ON_HOLD):
        raise ValidationError("Sólo se pueden agendar sesiones para PIA activo/pausado.")

    validate_session_time_policy(start, end)
    ensure_room_is_available_if_any(room, start, end, ignore_session_id=ignore_session_id)
    ensure_professional_is_free(professional, start, end, ignore_session_id=ignore_session_id)
    # Validar al menos el estudiante principal de la derivación
    ensure_student_is_free(referral.student, start, end, ignore_session_id=ignore_session_id)

    if expected_attendees_count is not None:
        validate_group_size(session_type, int(expected_attendees_count))


# =========================
# Asistencia
# =========================
def validate_attendance_mark(mark: str) -> None:
    if mark not in dict(AttendanceMark.choices):
        raise ValidationError("Marcación de asistencia inválida.")

def ensure_attendance_unique(session: Session, student_id: int, *, ignore_attendance_id: int | None = None) -> None:
    qs = SessionAttendance.objects.filter(session=session, student_id=student_id)
    if ignore_attendance_id:
        qs = qs.exclude(id=ignore_attendance_id)
    if qs.exists():
        raise ValidationError("Ya existe una marcación de asistencia para el estudiante en esta sesión.")
