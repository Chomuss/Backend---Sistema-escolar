# apps/salas/services/reservations.py
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from ..choices import AccessPolicy, ReservationStatus
from ..models import Room, RoomFeature, RoomReservation
from ..policies import get_policies
from ..validators import user_is_room_manager, validate_reservation_data


def _duration_hours(start, end) -> float:
    return max(0.0, (end - start).total_seconds() / 3600.0)


def _auto_status_for(room: Room, actor, start, end) -> str:
    pol = get_policies()
    req_approval_over = float(pol["REQUIRES_APPROVAL_OVER_HOURS"])
    dur = _duration_hours(start, end)

    if room.access_policy == AccessPolicy.PRIVATE and not user_is_room_manager(actor, room):
        # No debería llegar aquí por validator, pero por seguridad
        raise PermissionDenied("Sala privada: solo administradores de sala pueden reservar.")

    # Si es manager, puede aprobar en el acto
    if user_is_room_manager(actor, room):
        return ReservationStatus.APPROVED

    # Restricted: por defecto pendiente
    if room.access_policy == AccessPolicy.RESTRICTED:
        return ReservationStatus.PENDING

    # Open + duración larga → pendiente
    if dur > req_approval_over:
        return ReservationStatus.PENDING

    # Open + duración corta → aprobada
    return ReservationStatus.APPROVED


@transaction.atomic
def create_reservation(
    *,
    actor,
    room: Room,
    start,
    end,
    expected_attendance: int | None = None,
    requested_feature_ids: Iterable[int] | None = None,
    purpose: str = "CLS",
    source: str = "MAN",
    course=None,
    teacher=None,
    title: str = "",
    description: str = "",
    students_snapshot: dict[str, Any] | None = None,
) -> RoomReservation:
    """
    Crea una reserva validando políticas, accesos y solapamientos.
    Determina estado automático (APPROVED/PENDING) según políticas.
    """
    validate_reservation_data(
        user=actor,
        room=room,
        start=start,
        end=end,
        expected_attendance=expected_attendance,
        requested_features=requested_feature_ids or [],
    )

    status = _auto_status_for(room, actor, start, end)

    obj = RoomReservation.objects.create(
        room=room,
        course=course,
        teacher=teacher,
        requested_by=actor,
        purpose=purpose,
        source=source,
        title=title,
        description=description,
        start=start,
        end=end,
        status=status,
        expected_attendance=expected_attendance,
        students_snapshot=students_snapshot,
    )
    if requested_feature_ids:
        feats = RoomFeature.objects.filter(id__in=set(requested_feature_ids))
        obj.requested_features.set(feats)

    # Si el actor es manager y status=APPROVED, setea approved_by/at
    if status == ReservationStatus.APPROVED and user_is_room_manager(actor, room):
        obj.approved_by = actor
        obj.approved_at = timezone.now()
        obj.save(update_fields=["approved_by", "approved_at"])

    return obj


@transaction.atomic
def update_reservation(
    *,
    actor,
    reservation: RoomReservation,
    data: dict[str, Any],
) -> RoomReservation:
    """
    Actualiza la reserva y revalida solapamientos.
    Si la duración supera el umbral, puede pasar a PENDING (si actor no es manager).
    """
    # Extrae campos relevantes
    start = data.get("start", reservation.start)
    end = data.get("end", reservation.end)
    room = data.get("room", reservation.room)
    expected_attendance = data.get("expected_attendance", reservation.expected_attendance)
    feature_ids = data.pop("requested_feature_ids", None)

    # Revalidación integral (ignorando la propia reserva)
    validate_reservation_data(
        user=actor,
        room=room,
        start=start,
        end=end,
        expected_attendance=expected_attendance,
        requested_features=feature_ids or list(reservation.requested_features.values_list("id", flat=True)),
        ignore_reservation_id=reservation.id,
    )

    # Aplica cambios
    for k, v in data.items():
        setattr(reservation, k, v)
    reservation.start = start
    reservation.end = end
    reservation.room = room
    reservation.expected_attendance = expected_attendance

    # Estado si cambian tiempos y actor no es manager
    pol = get_policies()
    req_approval_over = float(pol["REQUIRES_APPROVAL_OVER_HOURS"])
    if not user_is_room_manager(actor, room) and _duration_hours(start, end) > req_approval_over:
        if reservation.status == ReservationStatus.APPROVED:
            reservation.status = ReservationStatus.PENDING
            reservation.approved_by = None
            reservation.approved_at = None

    reservation.save()

    if feature_ids is not None:
        feats = RoomFeature.objects.filter(id__in=set(feature_ids))
        reservation.requested_features.set(feats)

    return reservation


@transaction.atomic
def cancel_reservation(*, actor, reservation: RoomReservation, reason: str = "") -> RoomReservation:
    """
    Cancela una reserva, respetando ventana de cancelación.
    Managers pueden cancelar en cualquier momento; solicitantes hasta cierta anticipación.
    """
    if reservation.status in (ReservationStatus.CANCELLED, ReservationStatus.REJECTED, ReservationStatus.COMPLETED):
        return reservation

    pol = get_policies()
    window = int(pol["DEFAULT_CANCELLATION_WINDOW_MIN"])

    if not user_is_room_manager(actor, reservation.room):
        # ventana mínima antes del inicio
        if timezone.now() > reservation.start - timezone.timedelta(minutes=max(0, window)):
            raise PermissionDenied("Fuera de la ventana de cancelación permitida.")

        # Debe ser el solicitante
        if getattr(reservation, "requested_by_id", None) != getattr(actor, "id", None):
            raise PermissionDenied("Solo el solicitante o un administrador de sala puede cancelar esta reserva.")

    reservation.status = ReservationStatus.CANCELLED
    reservation.description = (reservation.description or "") + (f"\n[Cancelada] {reason}" if reason else "")
    reservation.save(update_fields=["status", "description"])
    return reservation


@transaction.atomic
def approve_reservation(*, approver, reservation: RoomReservation) -> RoomReservation:
    if not user_is_room_manager(approver, reservation.room):
        raise PermissionDenied("No autorizado para aprobar.")
    if reservation.status not in (ReservationStatus.PENDING, ReservationStatus.REJECTED):
        raise ValidationError("La reserva no está pendiente de aprobación.")
    # Última validación de solapamientos por seguridad
    validate_reservation_data(
        user=approver, room=reservation.room, start=reservation.start, end=reservation.end,
        expected_attendance=reservation.expected_attendance,
        requested_features=list(reservation.requested_features.values_list("id", flat=True)),
        ignore_reservation_id=reservation.id,
    )
    reservation.status = ReservationStatus.APPROVED
    reservation.approved_by = approver
    reservation.approved_at = timezone.now()
    reservation.save(update_fields=["status", "approved_by", "approved_at"])
    return reservation


@transaction.atomic
def reject_reservation(*, approver, reservation: RoomReservation, reason: str = "") -> RoomReservation:
    if not user_is_room_manager(approver, reservation.room):
        raise PermissionDenied("No autorizado para rechazar.")
    if reservation.status not in (ReservationStatus.PENDING, ReservationStatus.APPROVED):
        # permitimos rechazar incluso si estaba aprobada pero aún no inicia
        pass
    reservation.status = ReservationStatus.REJECTED
    reservation.approved_by = None
    reservation.approved_at = None
    reservation.description = (reservation.description or "") + (f"\n[Rechazada] {reason}" if reason else "")
    reservation.save(update_fields=["status", "approved_by", "approved_at", "description"])
    return reservation


@transaction.atomic
def check_in(*, actor, reservation: RoomReservation) -> RoomReservation:
    now = timezone.now()
    if reservation.status not in (ReservationStatus.APPROVED,):
        raise ValidationError("Solo reservas aprobadas pueden hacer check-in.")
    # Permite check-in dentro de una ventana razonable (30 min antes del inicio)
    if now < reservation.start - timezone.timedelta(minutes=30):
        raise ValidationError("Aún no es hora de check-in.")
    reservation.status = ReservationStatus.CHECKED_IN
    reservation.checkin_at = now
    reservation.save(update_fields=["status", "checkin_at"])
    return reservation


@transaction.atomic
def check_out(*, actor, reservation: RoomReservation) -> RoomReservation:
    if reservation.status not in (ReservationStatus.CHECKED_IN, ReservationStatus.APPROVED):
        raise ValidationError("La reserva no está en curso.")
    now = timezone.now()
    reservation.status = ReservationStatus.COMPLETED
    reservation.checkout_at = now
    reservation.save(update_fields=["status", "checkout_at"])
    return reservation
