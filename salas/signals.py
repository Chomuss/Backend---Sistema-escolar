from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .choices import ReservationStatus
from .models import RoomClosure, RoomReservation


# =========================
# Notificación opcional
# =========================
def _notify_many(event_key: str, recipients: Sequence, context: dict[str, Any]) -> None:
    """
    Wrapper resiliente: si notificaciones no está instalado, no rompe.
    """
    try:
        from notificaciones.services.hooks import notify_many
        notify_many(event_key=event_key, recipients=recipients, context=context, dispatch_now=True)
    except Exception:
        # Silencio si el módulo no existe o fallo temporal
        pass


def _recipients_for_reservation(res: RoomReservation) -> list:
    """
    Receptores por defecto: managers de la sala + solicitante + profesor (si lo hay).
    """
    recipients = set()
    # managers
    for u in res.room.managers.all():
        recipients.add(u)
    # solicitante y profesor
    if res.requested_by_id and res.requested_by:
        recipients.add(res.requested_by)
    if res.teacher_id and res.teacher:
        recipients.add(res.teacher)
    return list(recipients)


def _reservation_context(res: RoomReservation) -> dict[str, Any]:
    return {
        "reservation_id": res.id,
        "room": res.room.short_label(),
        "building": res.room.building.code,
        "status": res.status,
        "status_label": res.get_status_display(),
        "purpose": res.purpose,
        "purpose_label": res.get_purpose_display(),
        "start": res.start.isoformat(),
        "end": res.end.isoformat(),
        "title": res.title or res.get_purpose_display(),
        "course_id": res.course_id,
        "teacher_id": res.teacher_id,
        "requested_by_id": res.requested_by_id,
    }


# Guardamos el estado anterior para detectar transiciones
@receiver(pre_save, sender=RoomReservation)
def reservation_pre_save(sender, instance: RoomReservation, **kwargs):
    if instance.pk:
        try:
            old = RoomReservation.objects.only("status").get(pk=instance.pk)
            instance._old_status = old.status
        except RoomReservation.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None


@receiver(post_save, sender=RoomReservation)
def reservation_post_save(sender, instance: RoomReservation, created: bool, **kwargs):
    ctx = _reservation_context(instance)
    recipients = _recipients_for_reservation(instance)

    if created:
        # Nueva reserva: notifica creación (pendiente o aprobada)
        key = "salas.reserva_creada"
        _notify_many(key, recipients, ctx)
        if instance.status == ReservationStatus.APPROVED:
            _notify_many("salas.reserva_aprobada", recipients, ctx)
        return

    old = getattr(instance, "_old_status", None)
    new = instance.status

    if old != new:
        if new == ReservationStatus.APPROVED:
            _notify_many("salas.reserva_aprobada", recipients, ctx)
        elif new == ReservationStatus.REJECTED:
            _notify_many("salas.reserva_rechazada", recipients, ctx)
        elif new == ReservationStatus.CANCELLED:
            _notify_many("salas.reserva_cancelada", recipients, ctx)
        elif new == ReservationStatus.CHECKED_IN:
            _notify_many("salas.reserva_checkin", recipients, ctx)
        elif new == ReservationStatus.COMPLETED:
            _notify_many("salas.reserva_checkout", recipients, ctx)


@receiver(post_save, sender=RoomClosure)
def closure_post_save(sender, instance: RoomClosure, created: bool, **kwargs):
    if not created:
        return
    # Notifica a managers de la sala la creación de un cierre
    recipients = list(instance.room.managers.all())
    ctx = {
        "room": instance.room.short_label(),
        "building": instance.room.building.code,
        "title": instance.title or instance.get_reason_display(),
        "reason": instance.reason,
        "reason_label": instance.get_reason_display(),
        "start": instance.start.isoformat(),
        "end": instance.end.isoformat(),
        "closure_id": instance.id,
    }
    _notify_many("salas.cierre_creado", recipients, ctx)
