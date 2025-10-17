from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db.models import Q
from django.utils import timezone

from ..choices import OccupancyStatus, ReservationStatus, RoomState
from ..models import Room, RoomClosure, RoomReservation
from ..validators import ensure_room_is_available


# =========================
# Disponibilidad base
# =========================
def room_is_free(room: Room, start, end, *, ignore_reservation_id: int | None = None) -> bool:
    try:
        ensure_room_is_available(room, start, end, ignore_reservation_id=ignore_reservation_id)
        return True
    except Exception:
        return False


def find_free_rooms(
    *,
    start,
    end,
    capacity_min: int | None = None,
    feature_ids_all: Iterable[int] | None = None,
    building_id: int | None = None,
    room_types: Iterable[str] | None = None,
    exclude_room_ids: Iterable[int] | None = None,
    limit: int = 20,
) -> list[Room]:
    """
    Busca salas libres en el rango.
    - Filtra por capacidad mínima, features (TODAS), edificio, tipos, exclusiones.
    - Luego aplica verificación de solapamientos (cierres + reservas).
    """
    qs = Room.objects.filter(is_active=True, state=RoomState.OPERATIONAL)

    if building_id:
        qs = qs.filter(building_id=building_id)
    if room_types:
        qs = qs.filter(type__in=list(room_types))
    if capacity_min:
        qs = qs.filter(capacity__gte=int(capacity_min))
    if feature_ids_all:
        for fid in set(feature_ids_all):
            qs = qs.filter(features__id=fid)
    if exclude_room_ids:
        qs = qs.exclude(id__in=list(exclude_room_ids))

    # Preliminar por cierres/reservas
    # (optimizamos: excluimos las salas que sabemos que colisionan)
    conflict_room_ids = set(RoomClosure.objects.filter(
        _overlap_Q("start", "end", start, end)
    ).values_list("room_id", flat=True))

    blocking_status = [ReservationStatus.PENDING, ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN]
    conflict_room_ids |= set(RoomReservation.objects.filter(
        status__in=blocking_status
    ).filter(
        _overlap_Q("start", "end", start, end)
    ).values_list("room_id", flat=True))

    qs = qs.exclude(id__in=list(conflict_room_ids)).distinct().order_by("building__code", "code")

    # Verificación final por si faltó algo (y limit)
    out: list[Room] = []
    for room in qs[: max(1, min(limit, 100))]:
        if room_is_free(room, start, end):
            out.append(room)
    return out


def _overlap_Q(start_field: str, end_field: str, start, end) -> Q:
    return Q(**{f"{start_field}__lt": end}) & Q(**{f"{end_field}__gt": start})


# =========================
# Calendario simple sala
# =========================
def calendar(room: Room, start, end) -> list[dict[str, Any]]:
    """
    Devuelve una mezcla ordenada de eventos (cierres + reservas) para un rango.
    Estructura:
      { "kind": "closure"|"reservation",
        "id": <int>,
        "title": "...",
        "start": <datetime>,
        "end": <datetime>,
        "meta": {...}
      }
    """
    items: list[dict[str, Any]] = []

    # Cierres
    for c in RoomClosure.objects.filter(room=room).filter(_overlap_Q("start", "end", start, end)).order_by("start"):
        items.append({
            "kind": "closure",
            "id": c.id,
            "title": c.title or c.get_reason_display(),
            "start": c.start,
            "end": c.end,
            "meta": {
                "reason": c.reason,
                "reason_label": c.get_reason_display(),
                "description": c.description,
            },
        })

    # Reservas
    for r in RoomReservation.objects.filter(room=room).filter(_overlap_Q("start", "end", start, end)).order_by("start"):
        items.append({
            "kind": "reservation",
            "id": r.id,
            "title": r.title or r.get_purpose_display(),
            "start": r.start,
            "end": r.end,
            "meta": {
                "status": r.status,
                "status_label": r.get_status_display(),
                "purpose": r.purpose,
                "purpose_label": r.get_purpose_display(),
                "course": r.course_id,
                "teacher": r.teacher_id,
                "requested_by": r.requested_by_id,
            },
        })

    items.sort(key=lambda x: (x["start"], x["end"]))
    return items


# =========================
# Ocupación "ahora"
# =========================
def occupancy_now(room: Room, *, soon_minutes: int = 10) -> str:
    now = timezone.now()
    # ¿Hay reserva activa/aprobada?
    active_exists = RoomReservation.objects.filter(
        room=room,
        status__in=[ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN],
        start__lte=now,
        end__gte=now,
    ).exists()
    if active_exists:
        return OccupancyStatus.BUSY

    # ¿Hay reserva que comienza pronto?
    soon = now + timezone.timedelta(minutes=max(0, int(soon_minutes)))
    soon_exists = RoomReservation.objects.filter(
        room=room,
        status__in=[ReservationStatus.APPROVED, ReservationStatus.CHECKED_IN],
        start__gt=now,
        start__lte=soon,
    ).exists()
    return OccupancyStatus.SOON_BUSY if soon_exists else OccupancyStatus.FREE
