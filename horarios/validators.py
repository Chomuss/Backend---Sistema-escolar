# apps/horario/validators.py
from __future__ import annotations

from datetime import time

from django.core.exceptions import ValidationError


def validate_day_of_week(day: int):
    """Valida que el día esté entre 0 y 6 (Lunes=0, Domingo=6)."""
    if day is None or not isinstance(day, (int, str)):
        raise ValidationError("Debe especificar un día válido.")
    try:
        day_int = int(day)
    except ValueError:
        raise ValidationError("El día de semana debe ser un número entre 0 (Lunes) y 6 (Domingo).")
    if not (0 <= day_int <= 6):
        raise ValidationError("El día de semana debe estar entre 0 (Lunes) y 6 (Domingo).")


def validate_time_range(start: time | None, end: time | None, *, field_prefix: str = "", allow_equal: bool = False):
    """
    Valida rango horario: end > start cuando ambos están presentes.
    field_prefix permite mensajes como 'Nuevo' para excepciones reprogramadas.
    """
    if not start or not end:
        return
    if allow_equal and end == start:
        return
    if end <= start:
        pref = f"{field_prefix} " if field_prefix else ""
        raise ValidationError(f"La hora de fin {pref}debe ser posterior a la de inicio.")


def validate_block_or_time(time_block, start: time | None, end: time | None):
    """
    Reglas de exclusión:
      - Debe proveer un bloque O un rango (start & end), pero no ambos.
    """
    if time_block and (start or end):
        raise ValidationError("Use 'time_block' o el par 'start_time/end_time', pero no ambos.")
    if not time_block and not (start and end):
        raise ValidationError("Indique 'time_block' o bien 'start_time' y 'end_time'.")
