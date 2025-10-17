# apps/salas/services/export.py
from __future__ import annotations

import csv
from collections.abc import Iterable
from io import StringIO

from django.utils import timezone

from ..models import Room, RoomReservation


def export_room_ics(room: Room, start, end) -> str:
    """
    Genera un .ics (texto) con eventos de reservas aprobadas para la sala.
    No requiere librerías externas.
    """
    tz = timezone.get_current_timezone()
    events = RoomReservation.objects.filter(room=room, start__lt=end, end__gt=start) \
        .filter(status__in=("APR", "CHK")).order_by("start")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SisEscolar//Salas//ES",
        f"X-WR-CALNAME:{room.short_label()}",
    ]

    def fmt(dt):
        # UTC Zulu para compatibilidad
        return timezone.make_naive(dt.astimezone(timezone.utc), timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for r in events:
        uid = f"sis-escolar-sala-{room.id}-res-{r.id}@{room.building.code}"
        title = r.title or r.get_purpose_display()
        desc = (r.description or "").replace("\n", "\\n")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{fmt(r.created_at)}",
            f"DTSTART:{fmt(r.start)}",
            f"DTEND:{fmt(r.end)}",
            f"SUMMARY:{title}",
            f"DESCRIPTION:{desc}",
            f"LOCATION:{room.display_label()}",
            "END:VEVENT",
        ]

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def export_reservations_csv(qs: Iterable[RoomReservation]) -> str:
    """
    Exporta un conjunto de reservas a CSV (texto).
    """
    headers = [
        "id", "room", "building", "title", "purpose", "status",
        "start", "end", "teacher", "course", "requested_by", "expected_attendance",
    ]
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in qs:
        w.writerow([
            r.id, r.room.short_label(), r.room.building.code,
            r.title or r.get_purpose_display(), r.get_purpose_display(), r.get_status_display(),
            r.start.isoformat(), r.end.isoformat(),
            (r.teacher.get_full_name() or r.teacher.username) if r.teacher_id else "",
            str(r.course) if r.course_id else "",
            (r.requested_by.get_full_name() or r.requested_by.username) if r.requested_by_id else "",
            r.expected_attendance or "",
        ])
    return buf.getvalue()
