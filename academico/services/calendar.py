from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction

from ..models import AcademicCalendarEvent, AcademicPeriod


def list_events_between(*, period: AcademicPeriod, start, end):
    return AcademicCalendarEvent.objects.filter(period=period, start__lt=end, end__gt=start).order_by("start")


@transaction.atomic
def create_event(
    *,
    period: AcademicPeriod,
    title: str,
    event_type: str,
    start,
    end,
    location: str = "",
    notes: str = "",
) -> AcademicCalendarEvent:
    if end <= start:
        raise ValidationError("La fecha/hora de fin debe ser posterior al inicio.")
    ev = AcademicCalendarEvent.objects.create(
        period=period,
        title=title.strip(),
        event_type=event_type,
        start=start,
        end=end,
        location=location.strip(),
        notes=notes.strip(),
    )
    return ev


@transaction.atomic
def upsert_event(
    *,
    period: AcademicPeriod,
    title: str,
    event_type: str,
    start,
    end,
    location: str = "",
    notes: str = "",
) -> AcademicCalendarEvent:
    """
    Si existe un evento con igual (period, title, start), lo actualiza; si no, lo crea.
    """
    if end <= start:
        raise ValidationError("La fecha/hora de fin debe ser posterior al inicio.")
    ev, created = AcademicCalendarEvent.objects.get_or_create(
        period=period, title=title.strip(), start=start,
        defaults={"event_type": event_type, "end": end, "location": location.strip(), "notes": notes.strip()},
    )
    if not created:
        changed = False
        for f, v in {
            "event_type": event_type,
            "end": end,
            "location": location.strip(),
            "notes": notes.strip(),
        }.items():
            if getattr(ev, f) != v:
                setattr(ev, f, v)
                changed = True
        if changed:
            ev.full_clean()
            ev.save()
    return ev


@transaction.atomic
def cancel_event(*, event: AcademicCalendarEvent) -> AcademicCalendarEvent:
    """
    No elimina; marca como “cancelado” vía nota (opcionalmente podrías añadir un flag).
    """
    msg = "[Cancelado]"
    if msg not in (event.notes or ""):
        event.notes = f"{msg} {event.notes or ''}".strip()
        event.save(update_fields=["notes", "updated_at"])
    return event
