from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, QuerySet
from django.utils import timezone

from .choices import (
    AccessPolicy,
    ReservationStatus,
    RoomState,
)
from .models import Room, RoomClosure, RoomFeature, RoomReservation


# =========================
# Políticas (configurables)
# =========================
def _policies() -> dict:
    return {
        "MIN_ADVANCE_MINUTES": 30,
        "MAX_DURATION_HOURS": 6,
        "REQUIRES_APPROVAL_OVER_HOURS": 2,
        "DEFAULT_CANCELLATION_WINDOW_MIN": 15,
        "MANAGER_GROUPS": ("utp", "direccion", "ti"),
        "RESERVER_GROUPS": ("docentes", "ti", "direccion"),
        **getattr(settings, "SALAS_POLICIES", {}),
    }


# =========================
# Helpers de tiempo/capacidad
# =========================
def validate_time_range(start, end) -> None:
    if not start or not end:
        raise ValidationError("Debe indicar fecha/hora de inicio y término.")
    if end <= start:
        raise ValidationError("El término debe ser posterior al inicio.")

def validate_minimum_advance(start) -> None:
    mins = int(_policies()["MIN_ADVANCE_MINUTES"])
    if mins <= 0:
        return
    now = timezone.now()
    if start < now + timedelta(minutes=mins):
        raise ValidationError(f"Debe reservar con al menos {mins} minutos de anticipación.")

def validate_max_duration(start, end) -> None:
    max_h = int(_policies()["MAX_DURATION_HOURS"])
    if max_h <= 0:
        return
    delta_h = (end - start).total_seconds() / 3600.0
    if delta_h > max_h:
        raise ValidationError(f"La duración máxima permitida es de {max_h} horas.")

def validate_capacity(room: Room, expected_attendance: int | None) -> None:
    if expected_attendance is None:
        return
    if expected_attendance <= 0:
        raise ValidationError("La asistencia estimada debe ser un entero positivo.")
    if expected_attendance > room.capacity:
        raise ValidationError(f"La asistencia estimada ({expected_attendance}) supera la capacidad de la sala ({room.capacity}).")


# =========================
# Helpers de usuario/política
# =========================
def _user_in_groups(user, names: Iterable[str]) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return user.groups.filter(name__in=list(names or ())).exists()

def user_is_room_manager(user, room: Room) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    pol = _policies()
    if room.managers.filter(id=user.id).exists():
        return True
    if _user_in_groups(user, pol["MANAGER_GROUPS"]):
        return True
    return bool(getattr(user, "is_staff", False))

def user_can_reserve(user) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    pol = _policies()
    if _user_in_groups(user, pol["RESERVER_GROUPS"]):
        return True
    return bool(getattr(user, "is_staff", False))


# =========================
# Solapamientos (overlaps)
# =========================
def _overlap_filter(start_field: str, end_field: str, start, end) -> Q:
    # (start < existing_end) AND (end > existing_start)
    return Q(**{f"{start_field}__lt": end}) & Q(**{f"{end_field}__gt": start})

def _blocking_reservations_qs(room: Room) -> QuerySet[RoomReservation]:
    return room.reservations.filter(
        status__in=[ReservationStatus.PENDING, ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN]
    )

def ensure_room_is_available(
    room: Room,
    start,
    end,
    *,
    ignore_reservation_id: int | None = None,
) -> None:
    """
    Valida que la sala esté libre entre 'start' y 'end', considerando:
      - Estado de sala (operativa/activa).
      - Cierres/indisponibilidades.
      - Otras reservas bloqueantes (pendiente/aprobada/check-in).
    """
    if not room.is_active or room.state != RoomState.OPERATIONAL:
        raise ValidationError("La sala no está operativa o está inactiva.")

    # Cierres (indisponibilidad)
    closures = RoomClosure.objects.filter(room=room).filter(_overlap_filter("start", "end", start, end))
    if closures.exists():
        raise ValidationError("La sala tiene un cierre/indisponibilidad en el rango solicitado.")

    # Reservas (bloqueantes)
    res_qs = _blocking_reservations_qs(room).filter(_overlap_filter("start", "end", start, end))
    if ignore_reservation_id:
        res_qs = res_qs.exclude(id=ignore_reservation_id)
    if res_qs.exists():
        raise ValidationError("La sala ya está reservada en el rango solicitado.")


def validate_room_access_policy(user, room: Room) -> None:
    """
    Política de acceso:
      - OPEN: basta con que user_can_reserve = True
      - RESTRICTED: si no es manager, se permite crear pero queda 'PENDING' (lo maneja services); aquí solo verificamos permiso básico
      - PRIVATE: solo managers pueden reservar
    """
    if room.access_policy == AccessPolicy.PRIVATE and not user_is_room_manager(user, room):
        raise PermissionDenied("Esta sala es privada: solo administradores de sala pueden reservar.")
    if not user_can_reserve(user):
        raise PermissionDenied("No tiene permisos para solicitar reservas de salas.")


# =========================
# Validación full de reserva
# =========================
def validate_reservation_data(
    *,
    user,
    room: Room,
    start,
    end,
    expected_attendance: int | None,
    requested_features: Iterable[int] | None = None,
    ignore_reservation_id: int | None = None,
) -> None:
    validate_time_range(start, end)
    validate_minimum_advance(start)
    validate_max_duration(start, end)
    validate_capacity(room, expected_attendance)
    validate_room_access_policy(user, room)

    # Si piden features, que existan y sean de la sala (o al menos que la sala las tenga)
    if requested_features:
        # Validamos que los "feature ids" existan
        feats = RoomFeature.objects.filter(id__in=list(requested_features)).values_list("id", flat=True)
        missing = set(requested_features) - set(feats)
        if missing:
            raise ValidationError(f"Características inexistentes: {sorted(missing)}")

        # Reglas opcionales: exigir que la sala cuente con esas features
        lacking = RoomFeature.objects.filter(id__in=requested_features).exclude(rooms__id=room.id)
        if lacking.exists():
            names = ", ".join(lacking.values_list("name", flat=True))
            raise ValidationError(f"La sala no dispone de las características solicitadas: {names}")

    ensure_room_is_available(room, start, end, ignore_reservation_id=ignore_reservation_id)
