# apps/horario/utils.py
from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, time, timedelta

from .models import WeekDay


# ======================================================
# Tiempo y formato
# ======================================================
def parse_hhmm(value: str) -> time:
    """
    Convierte una cadena 'HH:MM' en objeto datetime.time.
    Retorna ValueError si el formato no es válido.
    """
    try:
        return datetime.strptime(value.strip(), "%H:%M").time()
    except Exception:
        raise ValueError(f"Formato inválido de hora: '{value}'. Use 'HH:MM'.")


def format_hhmm(t: time | None) -> str:
    """Devuelve hora en formato 'HH:MM' o vacío si es None."""
    return t.strftime("%H:%M") if t else ""


def overlaps(a_start: time | None, a_end: time | None,
             b_start: time | None, b_end: time | None) -> bool:
    """
    Determina si dos intervalos de tiempo se solapan.
    Retorna False si alguno de los intervalos está incompleto.
    """
    if not (a_start and a_end and b_start and b_end):
        return False
    return not (a_end <= b_start or a_start >= b_end)


# ======================================================
# Fechas y calendario
# ======================================================
def daterange(start: date, end: date) -> Iterator[date]:
    """Genera fechas día a día entre start y end (ambos incluidos)."""
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def dates_for_weekday(start: date, end: date, weekday: int) -> list[date]:
    """
    Devuelve todas las fechas dentro del rango que caen en el día indicado (0=Lunes..6=Domingo).
    """
    if weekday < 0 or weekday > 6:
        return []
    offset = (weekday - start.weekday()) % 7
    first = start + timedelta(days=offset)
    if first > end:
        return []
    return [first + timedelta(days=7 * i) for i in range(((end - first).days // 7) + 1)]


def weekday_label(weekday: int) -> str:
    """Devuelve etiqueta textual del día (Lunes, Martes, etc.)."""
    try:
        return WeekDay(weekday).label
    except Exception:
        return str(weekday)


# ======================================================
# Derivados de slot
# ======================================================
def ref_from_block_or_time(block_code: str | None,
                           start: time | None,
                           end: time | None,
                           day_label: str | None = None) -> str:
    """
    Genera una referencia legible de un bloque o rango horario.
    Ejemplo: 'Lunes 08:00-09:30' o 'B2'.
    """
    if block_code:
        return f"{day_label or ''} {block_code}".strip()
    if start and end:
        t_ref = f"{format_hhmm(start)}-{format_hhmm(end)}"
        return f"{day_label or ''} {t_ref}".strip()
    return day_label or ""


def interval_from_slot(slot) -> tuple[time, time]:
    """
    Devuelve (start, end) del slot, considerando bloque o rango horario.
    Lanza ValueError si no hay información de horario.
    """
    if getattr(slot, "time_block_id", None):
        return slot.time_block.start_time, slot.time_block.end_time
    if getattr(slot, "start_time", None) and getattr(slot, "end_time", None):
        return slot.start_time, slot.end_time
    raise ValueError(f"El slot {slot.id if hasattr(slot, 'id') else slot} no tiene información horaria válida.")
