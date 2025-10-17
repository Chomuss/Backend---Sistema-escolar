from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import (
    Asset,
    AssetState,
    Loan,
    LoanItem,
    LoanStatus,
    MaintenanceStatus,
    MaintenanceTicket,
    Reservation,
    ReservationItem,
    ReservationStatus,
    StockMovement,
)


# ==========================
# Helpers
# ==========================
def _get_asset_ids_for_reservation(resv: Reservation) -> list[int]:
    return list(ReservationItem.objects.filter(reservation=resv).values_list("asset_id", flat=True))


def _set_assets_state(asset_ids: list[int], state: str):
    if not asset_ids:
        return
    Asset.objects.filter(id__in=asset_ids).exclude(state=AssetState.BAJA).update(state=state)


def _auto_apply_stock_movements_enabled() -> bool:
    return bool(getattr(settings, "INVENTORY_AUTO_APPLY_STOCK_MOVEMENTS", True))


# ==========================
# Reservation: manejar estados -> sincronizar Activos
# ==========================
@receiver(pre_save, sender=Reservation)
def reservation_pre_save(sender, instance: Reservation, **kwargs):
    if instance.pk:
        try:
            old = Reservation.objects.get(pk=instance.pk)
            instance._old_status = old.status
        except Reservation.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None


@receiver(post_save, sender=Reservation)
def reservation_post_save(sender, instance: Reservation, created, **kwargs):
    old = getattr(instance, "_old_status", None)
    new = instance.status

    release_states = {ReservationStatus.CANCELADA, ReservationStatus.RECHAZADA, ReservationStatus.VENCIDA, ReservationStatus.CUMPLIDA}

    if old != ReservationStatus.APROBADA and new == ReservationStatus.APROBADA:
        asset_ids = _get_asset_ids_for_reservation(instance)
        if asset_ids:
            _set_assets_state(asset_ids, AssetState.RESERVADO)
        return

    if new in release_states:
        asset_ids = _get_asset_ids_for_reservation(instance)
        if asset_ids:
            _set_assets_state(asset_ids, AssetState.DISPONIBLE)


# ==========================
# Loan: manejar estados -> sincronizar Activos
# ==========================
@receiver(pre_save, sender=Loan)
def loan_pre_save(sender, instance: Loan, **kwargs):
    if instance.pk:
        try:
            old = Loan.objects.get(pk=instance.pk)
            instance._old_status = old.status
        except Loan.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None


@receiver(post_save, sender=Loan)
def loan_post_save(sender, instance: Loan, created, **kwargs):
    new = instance.status
    asset_ids = list(LoanItem.objects.filter(loan=instance).values_list("asset_id", flat=True))

    if not asset_ids:
        if instance.reservation_id:
            asset_ids = list(ReservationItem.objects.filter(reservation_id=instance.reservation_id).values_list("asset_id", flat=True))

    if not asset_ids:
        return

    if new == LoanStatus.ABIERTO:
        _set_assets_state(asset_ids, AssetState.PRESTADO)
    elif new == LoanStatus.DEVUELTO:
        _set_assets_state(asset_ids, AssetState.DISPONIBLE)
    elif new == LoanStatus.PERDIDO:
        _set_assets_state(asset_ids, AssetState.MANTENIMIENTO)


# ==========================
# MaintenanceTicket: sincronizar Activo según estado
# ==========================
@receiver(pre_save, sender=MaintenanceTicket)
def maintenance_pre_save(sender, instance: MaintenanceTicket, **kwargs):
    if instance.pk:
        try:
            old = MaintenanceTicket.objects.get(pk=instance.pk)
            instance._old_status = old.status
        except MaintenanceTicket.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None


@receiver(post_save, sender=MaintenanceTicket)
def maintenance_post_save(sender, instance: MaintenanceTicket, created, **kwargs):
    st = instance.status
    if st == MaintenanceStatus.PROCESO:
        if instance.asset.state != AssetState.BAJA:
            instance.asset.state = AssetState.MANTENIMIENTO
            instance.asset.save(update_fields=["state", "updated_at"])
    elif st == MaintenanceStatus.CERRADO:
        if instance.asset.state != AssetState.BAJA:
            instance.asset.state = AssetState.DISPONIBLE
            instance.asset.save(update_fields=["state", "updated_at"])


# ==========================
# StockMovement: aplicar automáticamente
# ==========================
@receiver(post_save, sender=StockMovement)
def stock_movement_post_save(sender, instance: StockMovement, created, **kwargs):
    if created and _auto_apply_stock_movements_enabled():
        try:
            with transaction.atomic():
                instance.apply()
        except Exception:
            pass
