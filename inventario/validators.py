from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime

from django.core.exceptions import ValidationError

from .models import Asset, AssetState, Consumable


# ==========================
# Validaciones de fechas
# ==========================
def validate_reservation_range(start, end):
    if not (start and end):
        raise ValidationError("Debe indicar fecha/hora de inicio y fin.")
    if end <= start:
        raise ValidationError("La fecha/hora de fin debe ser posterior al inicio.")


def validate_loan_range(delivered_at, due_at):
    if not (delivered_at and due_at):
        raise ValidationError("Debe indicar 'delivered_at' y 'due_at'.")
    if due_at <= delivered_at:
        raise ValidationError("La fecha de compromiso debe ser posterior a la entrega.")


def validate_warranty_dates(purchase_date: date | None, warranty_end: date | None):
    if warranty_end and purchase_date and warranty_end < purchase_date:
        raise ValidationError("La garantía no puede finalizar antes de la compra.")


# ==========================
# Validaciones de ubicaciones/activos
# ==========================
def validate_asset_location_exclusive(room, location):
    if room and location:
        raise ValidationError("Use sala o ubicación (bodega), no ambas.")


def validate_asset_can_change_state(asset: Asset, to_state: str):
    """Bloqueos simples de transición de estado."""
    if asset.state == AssetState.BAJA and to_state != AssetState.BAJA:
        raise ValidationError("Un activo dado de BAJA no puede cambiar a otro estado.")


def validate_unique_serial_if_required(category, serial: str | None):
    if not serial:
        return
    if getattr(category, "track_serial", True):
        from django.db.models import Q
        clash = Asset.objects.filter(Q(serial_number=serial)).exists()
        if clash:
            raise ValidationError("El N° de serie ya existe en otro activo.")


# ==========================
# Stock / Movimientos
# ==========================
def validate_stock_movement(movement_type: str, quantity: int, consumable: Consumable):
    from .models import MovementType
    if movement_type not in MovementType.values:
        raise ValidationError("Tipo de movimiento inválido.")
    if quantity is None or int(quantity) == 0:
        raise ValidationError("La cantidad debe ser no nula (positiva para IN/OUT).")
    if movement_type == MovementType.SALIDA and consumable.stock - int(quantity) < 0:
        raise ValidationError("Stock insuficiente para SALIDA.")


# ==========================
# Disponibilidad
# ==========================
def ensure_assets_available_between(
    asset_ids: Iterable[int],
    start: datetime,
    end: datetime,
    *,
    ignore_reservation_id: int | None = None,
    ignore_loans: bool = False
):
    try:
        from .services import AvailabilityService
        ok = AvailabilityService.assets_available_between(
            asset_ids, start, end,
            ignore_reservation_id=ignore_reservation_id,
            ignore_loans=ignore_loans
        )
        if ok is False:
            raise ValidationError("Uno o más activos no están disponibles en el rango solicitado.")
    except Exception:
        return
