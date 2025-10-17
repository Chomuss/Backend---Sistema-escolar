# apps/inventario/services.py
from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from io import StringIO

from django.db import models, transaction
from django.utils.timezone import get_current_timezone, is_aware, make_aware

from .models import *


# =========================================================
# Utilidades de tiempo / solapes
# =========================================================
def _aware(dt: datetime) -> datetime:
    if dt is None:
        return dt
    if is_aware(dt):
        return dt
    return make_aware(dt, get_current_timezone())

def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return not (a_end <= b_start or a_start >= b_end)


# =========================================================
# Disponibilidad
# =========================================================
class AvailabilityService:
    @staticmethod
    def asset_blockers_between(
        asset_id: int,
        start: datetime,
        end: datetime,
        *,
        ignore_reservation_id: int | None = None,
        ignore_loans: bool = False
    ) -> list[dict]:
        start, end = _aware(start), _aware(end)
        blockers: list[dict] = []

        try:
            asset = Asset.objects.only("id", "state").get(id=asset_id)
        except Asset.DoesNotExist:
            return [{"type": "NOT_FOUND", "detail": f"Asset {asset_id} no existe"}]

        if asset.state in (AssetState.MANTENIMIENTO, AssetState.BAJA):
            blockers.append({"type": "STATE", "detail": f"Estado {asset.get_state_display()}"})

        resv_qs = (ReservationItem.objects
                   .filter(asset_id=asset_id, reservation__status=ReservationStatus.APROBADA)
                   .select_related("reservation"))
        if ignore_reservation_id:
            resv_qs = resv_qs.exclude(reservation_id=ignore_reservation_id)
        for it in resv_qs:
            r = it.reservation
            if _overlaps(r.start, r.end, start, end):
                blockers.append({"type": "RESERVATION", "id": r.id, "range": (r.start, r.end)})

        if not ignore_loans:
            loan_items = (LoanItem.objects
                          .filter(asset_id=asset_id, loan__status__in=[LoanStatus.ABIERTO, LoanStatus.VENCIDO])
                          .select_related("loan"))
            for li in loan_items:
                ln = li.loan
                l_start = ln.delivered_at or start
                l_end = ln.returned_at or ln.due_at or end
                if l_start and l_end and _overlaps(l_start, l_end, start, end):
                    blockers.append({"type": "LOAN", "id": ln.id, "range": (l_start, l_end)})

        return blockers

    @staticmethod
    def asset_is_available_between(
        asset_id: int, start: datetime, end: datetime, *,
        ignore_reservation_id: int | None = None,
        ignore_loans: bool = False
    ) -> bool:
        return len(AvailabilityService.asset_blockers_between(
            asset_id, start, end, ignore_reservation_id=ignore_reservation_id, ignore_loans=ignore_loans
        )) == 0

    @staticmethod
    def assets_available_between(
        asset_ids: Iterable[int], start: datetime, end: datetime, *,
        ignore_reservation_id: int | None = None,
        ignore_loans: bool = False
    ) -> bool:
        for aid in asset_ids:
            if not AvailabilityService.asset_is_available_between(
                aid, start, end,
                ignore_reservation_id=ignore_reservation_id,
                ignore_loans=ignore_loans
            ):
                return False
        return True

    @staticmethod
    def first_available_assets(
        qs: models.QuerySet, start: datetime, end: datetime, *, limit: int = 10
    ) -> list[int]:
        start, end = _aware(start), _aware(end)
        out: list[int] = []
        for a in qs.only("id", "state")[: max(200, limit * 5)]:  # breve heurística
            if a.state in (AssetState.MANTENIMIENTO, AssetState.BAJA):
                continue
            if AvailabilityService.asset_is_available_between(a.id, start, end):
                out.append(a.id)
                if len(out) >= limit:
                    break
        return out


# ===============
# Asignación
# ===============
class AllocationEngine:

    @staticmethod
    def allocate_for_reservation(reservation: Reservation, asset_ids: list[int] | None = None) -> list[int]:
        start, end = reservation.start, reservation.end

        if asset_ids:
            if not AvailabilityService.assets_available_between(asset_ids, start, end, ignore_reservation_id=reservation.id):
                raise ValueError("Activos no disponibles para el rango de la reserva.")
            return asset_ids

        existing_ids = list(ReservationItem.objects.filter(reservation=reservation).values_list("asset_id", flat=True))
        if existing_ids:
            if not AvailabilityService.assets_available_between(existing_ids, start, end, ignore_reservation_id=reservation.id):
                raise ValueError("Ítems de la reserva no están disponibles en ese rango.")
            return existing_ids
        
        suggest_qs = Asset.objects.filter(state__in=[AssetState.DISPONIBLE, AssetState.RESERVADO]).order_by("id")
        return AvailabilityService.first_available_assets(suggest_qs, start, end, limit=5)


# ============
# Prestamos
# ============
@dataclass
class LoanDeliverPayload:
    delivered_at: datetime
    due_at: datetime
    items: list[dict]

@dataclass
class LoanReturnPayload:
    returned_at: datetime
    items: list[dict] 

class LoanService:

    @staticmethod
    @transaction.atomic
    def deliver(loan: Loan, payload: LoanDeliverPayload) -> Loan:
        dl, due = _aware(payload.delivered_at), _aware(payload.due_at)
        if due <= dl:
            raise ValueError("La fecha de compromiso debe ser posterior a la entrega.")

        items = payload.items or []
        if items:
            LoanItem.objects.filter(loan=loan).delete()
            for it in items:
                LoanItem.objects.create(loan=loan, asset_id=it["asset"], condition_out=it.get("condition_out", ""))
        elif loan.reservation_id and not loan.items.exists():
            resv_ids = list(ReservationItem.objects.filter(reservation_id=loan.reservation_id).values_list("asset_id", flat=True))
            for a in resv_ids:
                LoanItem.objects.get_or_create(loan=loan, asset_id=a)

        asset_ids = list(loan.items.values_list("asset_id", flat=True))
        if not asset_ids:
            raise ValueError("El préstamo no tiene activos asignados.")
        
        if not AvailabilityService.assets_available_between(asset_ids, dl, due, ignore_loans=False):
            raise ValueError("Uno o más activos no están disponibles para entregar en ese rango.")

        loan.delivered_at = dl
        loan.due_at = due
        loan.status = LoanStatus.ABIERTO
        loan.save(update_fields=["delivered_at", "due_at", "status", "updated_at"])

        Asset.objects.filter(id__in=asset_ids).exclude(state=AssetState.BAJA).update(state=AssetState.PRESTADO)
        return loan

    @staticmethod
    @transaction.atomic
    def return_(loan: Loan, payload: LoanReturnPayload) -> Loan:
        rt = _aware(payload.returned_at)
        if loan.delivered_at and rt < loan.delivered_at:
            raise ValueError("La devolución no puede ser anterior a la entrega.")

        for it in payload.items or []:
            try:
                li = LoanItem.objects.get(loan=loan, asset_id=it["asset"])
                li.condition_in = it.get("condition_in", li.condition_in)
                li.save(update_fields=["condition_in", "updated_at"])
            except LoanItem.DoesNotExist:
                continue

        loan.returned_at = rt
        loan.status = LoanStatus.DEVUELTO
        loan.save(update_fields=["returned_at", "status", "updated_at"])
        asset_ids = list(loan.items.values_list("asset_id", flat=True))
        Asset.objects.filter(id__in=asset_ids).exclude(state=AssetState.BAJA).update(state=AssetState.DISPONIBLE)
        return loan

    @staticmethod
    @transaction.atomic
    def mark_lost(loan: Loan) -> Loan:
        loan.status = LoanStatus.PERDIDO
        loan.save(update_fields=["status", "updated_at"])
        asset_ids = list(loan.items.values_list("asset_id", flat=True))
        Asset.objects.filter(id__in=asset_ids).exclude(state=AssetState.BAJA).update(state=AssetState.MANTENIMIENTO)
        return loan

    @staticmethod
    @transaction.atomic
    def close(loan: Loan) -> Loan:
        if loan.status not in (LoanStatus.DEVUELTO, LoanStatus.PERDIDO):
            raise ValueError("Sólo préstamos DEVUELTO o PERDIDO pueden cerrarse.")
        loan.status = LoanStatus.CERRADO
        loan.save(update_fields=["status", "updated_at"])
        return loan

    @staticmethod
    @transaction.atomic
    def extend(loan: Loan, new_due_at: datetime) -> Loan:
        new_due_at = _aware(new_due_at)
        if loan.delivered_at and new_due_at <= loan.delivered_at:
            raise ValueError("'due_at' debe ser posterior a 'delivered_at'.")
        asset_ids = list(loan.items.values_list("asset_id", flat=True))
        if not AvailabilityService.assets_available_between(asset_ids, loan.delivered_at or new_due_at, new_due_at, ignore_loans=False):
            raise ValueError("No es posible extender: se producirían conflictos de disponibilidad.")
        loan.due_at = new_due_at
        loan.save(update_fields=["due_at", "updated_at"])
        return loan


# =========================================================
# Mantención
# =========================================================
class MaintenanceService:
    @staticmethod
    @transaction.atomic
    def start(ticket: MaintenanceTicket, *, assigned_to: int | None = None):
        if ticket.status not in (MaintenanceStatus.ABIERTO, MaintenanceStatus.ESPERA):
            raise ValueError("El ticket debe estar ABIERTO o EN ESPERA para iniciar.")
        ticket.status = MaintenanceStatus.PROCESO
        if assigned_to is not None:
            ticket.assigned_to_id = assigned_to
        ticket.save(update_fields=["status", "assigned_to", "updated_at"])
        ticket.asset.state = AssetState.MANTENIMIENTO
        ticket.asset.save(update_fields=["state", "updated_at"])
        return ticket

    @staticmethod
    @transaction.atomic
    def hold(ticket: MaintenanceTicket):
        if ticket.status != MaintenanceStatus.PROCESO:
            raise ValueError("El ticket debe estar EN PROCESO para pasar a ESPERA.")
        ticket.status = MaintenanceStatus.ESPERA
        ticket.save(update_fields=["status", "updated_at"])
        return ticket

    @staticmethod
    @transaction.atomic
    def close(ticket: MaintenanceTicket, *, cost=None):
        if ticket.status == MaintenanceStatus.CERRADO:
            return ticket
        ticket.status = MaintenanceStatus.CERRADO
        if cost is not None:
            ticket.cost = cost
        ticket.save(update_fields=["status", "cost", "updated_at"])
        ticket.asset.state = AssetState.DISPONIBLE
        ticket.asset.save(update_fields=["state", "updated_at"])
        return ticket


# =========================================================
# Auditoria
# =========================================================
class AuditService:
    @staticmethod
    @transaction.atomic
    def load_entries(session: AuditSession, rows: list[dict]) -> tuple[int, int]:
        if session.status != AuditStatus.ABIERTA:
            raise ValueError("La auditoría debe estar ABIERTA para cargar resultados.")
        created, updated = 0, 0
        for row in rows:
            asset_id = row.get("asset")
            if not asset_id:
                continue
            obj, was_created = AuditEntry.objects.update_or_create(
                session=session,
                asset_id=asset_id,
                defaults={
                    "found": bool(row.get("found", True)),
                    "location_mismatch": bool(row.get("location_mismatch", False)),
                    "notes": row.get("notes", ""),
                }
            )
            created += int(was_created)
            updated += int(not was_created)
        return created, updated

    @staticmethod
    @transaction.atomic
    def close(session: AuditSession) -> AuditSession:
        if session.status != AuditStatus.ABIERTA:
            return session
        session.status = AuditStatus.CERRADA
        session.save(update_fields=["status", "updated_at"])
        return session


# =========================================================
# Export CSV simple
# =========================================================
class ExportService:
    ASSET_FIELDS = [
        "id", "code", "category__name", "brand", "model",
        "state", "room__name", "location__name", "assigned_to__username",
        "purchase_date", "warranty_end", "purchase_cost",
    ]

    CONSUMABLE_FIELDS = [
        "id", "sku", "name", "unit", "stock", "min_stock",
        "supplier__name", "location__name", "room__name",
    ]

    @staticmethod
    def queryset_to_csv(qs: models.QuerySet, fields: list[str], header: list[str] | None = None) -> str:
        data = qs.values_list(*fields)
        out = StringIO()
        writer = csv.writer(out)
        if header:
            writer.writerow(header)
        else:
            writer.writerow(fields)
        for row in data:
            writer.writerow(row)
        return out.getvalue()

    @staticmethod
    def assets_csv(qs: models.QuerySet | None = None) -> str:
        qs = qs or Asset.objects.all()
        header = ["ID", "Código", "Categoría", "Marca", "Modelo", "Estado", "Sala", "Ubicación", "Asignado a", "Compra", "Fin Garantía", "Costo"]
        return ExportService.queryset_to_csv(qs, ExportService.ASSET_FIELDS, header)

    @staticmethod
    def consumables_csv(qs: models.QuerySet | None = None) -> str:
        qs = qs or Consumable.objects.all()
        header = ["ID", "SKU", "Nombre", "Unidad", "Stock", "Stock Mín.", "Proveedor", "Ubicación", "Sala"]
        return ExportService.queryset_to_csv(qs, ExportService.CONSUMABLE_FIELDS, header)
