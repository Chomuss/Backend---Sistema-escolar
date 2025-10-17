# apps/salas/services/sync.py
from __future__ import annotations

from ..choices import ReservationPurpose, ReservationSource, ReservationStatus
from ..models import Room, RoomReservation


def sync_from_timetable(*, room: Room, date_from, date_to, dry_run: bool = True) -> int:
    """
    Sincroniza 'clases' del módulo de horarios a reservas de la sala.
    Este código es defensivo (no asume un modelo exacto en horarios).
    - Crea reservas con source=TIMETABLE y purpose=CLASS.
    - No duplica si ya existe una reserva TIMETABLE con mismo rango.
    Retorna cantidad de elementos que crearía/creó.
    """
    try:
        # Intenta descubrir un modelo de bloques/slots de horarios
        from horarios.models import ClassSession  # <-- ajusta si tu modelo se llama distinto
        SessionModel = ClassSession
        get_qs = lambda r, f, t: SessionModel.objects.filter(room_id=r.id, start__lt=t, end__gt=f)
        to_reservation = lambda s: dict(
            start=s.start, end=s.end, course=getattr(s, "course", None), teacher=getattr(s, "teacher", None),
            title=getattr(s, "title", "") or "Clase",
        )
    except Exception:
        # Fallback: sin integración
        return 0

    count = 0
    qs = get_qs(room, date_from, date_to)
    for s in qs:
        payload = to_reservation(s)
        exists = RoomReservation.objects.filter(
            room=room, start=payload["start"], end=payload["end"], source=ReservationSource.TIMETABLE
        ).exists()
        if exists:
            continue
        count += 1
        if not dry_run:
            RoomReservation.objects.create(
                room=room,
                start=payload["start"],
                end=payload["end"],
                course=payload.get("course"),
                teacher=payload.get("teacher"),
                title=payload.get("title"),
                purpose=ReservationPurpose.CLASS,
                source=ReservationSource.TIMETABLE,
                status=ReservationStatus.APPROVED,  # timetables se consideran aprobados
            )
    return count
