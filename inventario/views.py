# apps/inventario/views.py
from __future__ import annotations

from datetime import datetime

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import HttpResponse
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters as drf_filters
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from .filters import *
from .models import *
from .permissions import *
from .serializers import *
from .services import *
from .services import AvailabilityService, ExportService


# ==========================================
# Helpers
# ==========================================
def _parse_iso_dt(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except Exception:
        raise ValidationError("Formato de fecha/hora inválido (usa ISO 8601).")

def _mark_assets_state(asset_ids: list[int], state: str):
    if asset_ids:
        Asset.objects.filter(id__in=asset_ids).update(state=state)

# ==========================================
# Catálogos
# ==========================================
class AssetCategoryViewSet(viewsets.ModelViewSet):
    queryset = AssetCategory.objects.all()
    serializer_class = AssetCategorySerializer
    permission_classes = [AuthenticatedReadOnlyOrStaffWrite]
    search_fields = ("code", "name")
    ordering_fields = ("name", "code")
    ordering = ("name",)


class SupplierViewSet(viewsets.ModelViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    permission_classes = [AuthenticatedReadOnlyOrStaffWrite]
    search_fields = ("name", "contact", "email", "phone")
    ordering_fields = ("name",)
    ordering = ("name",)


class LocationViewSet(viewsets.ModelViewSet):
    queryset = Location.objects.all()
    serializer_class = LocationSerializer
    permission_classes = [AuthenticatedReadOnlyOrStaffWrite]
    search_fields = ("name", "building")
    ordering_fields = ("building", "name")
    ordering = ("building", "name")


# ==========================================
# Assets
# ==========================================
class AssetViewSet(viewsets.ModelViewSet):
    queryset = Asset.objects.select_related("category", "supplier", "room", "location", "assigned_to", "assigned_course")
    permission_classes = [AssetPermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = AssetFilter
    search_fields = ("code", "serial_number", "brand", "model", "description", "notes")
    ordering_fields = ("code", "category__name", "state", "purchase_date")
    ordering = ("code",)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return AssetWriteSerializer
        return AssetReadSerializer

    # -------- Acciones de negocio --------
    @action(detail=True, methods=["post"], url_path="mark-maintenance")
    @transaction.atomic
    def mark_maintenance(self, request, pk=None):
        asset = self.get_object()
        note = request.data.get("note", "")
        asset.mark_maintenance(note=note)
        return Response(AssetReadSerializer(asset).data)

    @action(detail=True, methods=["post"], url_path="retire")
    @transaction.atomic
    def retire(self, request, pk=None):
        asset = self.get_object()
        reason = request.data.get("reason", "")
        asset.retire(reason=reason)
        return Response(AssetReadSerializer(asset).data)

    @action(detail=True, methods=["post"], url_path="move")
    @transaction.atomic
    def move(self, request, pk=None):
        asset = self.get_object()
        room = request.data.get("room")
        location = request.data.get("location")
        if room and location:
            raise ValidationError("Indique 'room' o 'location', pero no ambos.")
        if room is not None:
            asset.room_id = room
            asset.location = None
        if location is not None:
            asset.location_id = location
            asset.room = None
        asset.save(update_fields=["room", "location", "updated_at"])
        return Response(AssetReadSerializer(asset).data)

    @action(detail=True, methods=["post"], url_path="assign")
    @transaction.atomic
    def assign(self, request, pk=None):
        asset = self.get_object()
        assigned_to = request.data.get("assigned_to")
        assigned_course = request.data.get("assigned_course")
        asset.assigned_to_id = assigned_to
        asset.assigned_course_id = assigned_course
        asset.save(update_fields=["assigned_to", "assigned_course", "updated_at"])
        return Response(AssetReadSerializer(asset).data)

    @action(detail=False, methods=["post"], url_path="bulk-import")
    @transaction.atomic
    def bulk_import(self, request):
        if not isinstance(request.data, list):
            raise ValidationError("Envía una lista de objetos para importación.")
        ok_ids, errors = [], []
        for idx, item in enumerate(request.data):
            ser = AssetBulkItemSerializer(data=item)
            if not ser.is_valid():
                errors.append({"index": idx, "errors": ser.errors})
                continue
            obj = Asset.objects.create(**ser.validated_data)
            ok_ids.append(obj.id)
        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_201_CREATED
        return Response({"ok_ids": ok_ids, "errors": errors}, status=code)

        # --- export CSV (respeta filtros actuales) ---
    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        csv_str = ExportService.assets_csv(qs)
        resp = HttpResponse(csv_str, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="assets.csv"'
        return resp

    # --- sugerir disponibles en rango ---
    @action(detail=False, methods=["get"], url_path="suggest-available")
    def suggest_available(self, request):
        start = request.query_params.get("start")
        end = request.query_params.get("end")
        limit = int(request.query_params.get("limit", 10))
        if not (start and end):
            raise ValidationError("Debe indicar 'start' y 'end' (ISO 8601).")

        from django.utils.dateparse import parse_datetime
        st, en = parse_datetime(start), parse_datetime(end)
        if not st or not en:
            raise ValidationError("Fechas inválidas. Use ISO 8601.")
        if en <= st:
            raise ValidationError("'end' debe ser posterior a 'start'.")

        base_qs = self.filter_queryset(self.get_queryset())
        ids = AvailabilityService.first_available_assets(base_qs, st, en, limit=limit)
        data = AssetReadSerializer(base_qs.filter(id__in=ids), many=True).data
        return Response({"count": len(ids), "results": data})


# ==========================================
# Consumibles + stock
# ==========================================
class ConsumableViewSet(viewsets.ModelViewSet):
    queryset = Consumable.objects.select_related("supplier", "location", "room").all()
    permission_classes = [ConsumablePermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = ConsumableFilter
    search_fields = ("sku", "name", "notes")
    ordering_fields = ("name", "stock", "min_stock")
    ordering = ("name",)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ConsumableWriteSerializer
        return ConsumableReadSerializer

    @action(detail=False, methods=["post"], url_path="stock/batch")
    @transaction.atomic
    def stock_batch(self, request):
        if not isinstance(request.data, list) or not request.data:
            raise ValidationError("Envía una lista de movimientos.")
        created = []
        for payload in request.data:
            ser = StockBatchSerializer(data=payload)
            ser.is_valid(raise_exception=True)
            mv: StockMovement = ser.to_movement(request.user)
            mv.full_clean()
            mv.save()
            mv.apply()
            created.append(mv.id)
        return Response({"movements": created}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="add-stock")
    @transaction.atomic
    def add_stock(self, request, pk=None):
        cons = self.get_object()
        qty = int(request.data.get("quantity", 0))
        if qty <= 0:
            raise ValidationError("quantity debe ser positivo.")
        mv = StockMovement(consumable=cons, movement_type=MovementType.ENTRADA, quantity=qty, user=request.user, reason=request.data.get("reason", ""))
        mv.full_clean(); mv.save(); mv.apply()
        return Response(StockMovementSerializer(mv).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="consume")
    @transaction.atomic
    def consume(self, request, pk=None):
        cons = self.get_object()
        qty = int(request.data.get("quantity", 0))
        if qty <= 0:
            raise ValidationError("quantity debe ser positivo.")
        mv = StockMovement(consumable=cons, movement_type=MovementType.SALIDA, quantity=qty, user=request.user, reason=request.data.get("reason", ""))
        mv.full_clean(); mv.save(); mv.apply()
        return Response(StockMovementSerializer(mv).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="adjust")
    @transaction.atomic
    def adjust(self, request, pk=None):
        cons = self.get_object()
        qty = int(request.data.get("quantity", 0))
        if qty == 0:
            raise ValidationError("quantity no puede ser 0 en un ajuste.")
        mv = StockMovement(consumable=cons, movement_type=MovementType.AJUSTE, quantity=qty, user=request.user, reason=request.data.get("reason", ""))
        mv.full_clean(); mv.save(); mv.apply()
        return Response(StockMovementSerializer(mv).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        csv_str = ExportService.consumables_csv(qs)
        resp = HttpResponse(csv_str, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="consumables.csv"'
        return resp


# ==========================================
# Reservas
# ==========================================
class ReservationViewSet(viewsets.ModelViewSet):
    queryset = Reservation.objects.select_related("requested_by", "course").prefetch_related("items__asset")
    permission_classes = [ReservationPermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = ReservationFilter
    search_fields = ("notes", "requested_by__username")
    ordering_fields = ("start", "end", "status")
    ordering = ("-created_at",)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ReservationWriteSerializer
        return ReservationReadSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        status_q = self.request.query_params.get("status")
        requester = self.request.query_params.get("requested_by")
        if status_q:
            qs = qs.filter(status=status_q)
        if requester:
            qs = qs.filter(requested_by_id=requester)
        return qs

    # ------ Acciones  ------
    @action(detail=True, methods=["post"], url_path="approve")
    @transaction.atomic
    def approve(self, request, pk=None):
        resv: Reservation = self.get_object()
        if resv.status != ReservationStatus.PENDIENTE:
            raise ValidationError("Sólo reservas PENDIENTE pueden aprobarse.")
        payload = ReservationActionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        asset_ids = payload.validated_data.get("asset_ids") or []
        try:
            assigned = AllocationEngine.allocate_for_reservation(resv, asset_ids)
        except ValueError as e:
            raise ValidationError(str(e))
        resv.status = ReservationStatus.APROBADA
        resv.notes = (resv.notes + (" · " + payload.validated_data.get("notes", ""))).strip()
        resv.save(update_fields=["status", "notes", "updated_at"])
        if assigned:
            ReservationItem.objects.filter(reservation=resv).exclude(asset_id__in=assigned).delete()
            existing = set(ReservationItem.objects.filter(reservation=resv).values_list("asset_id", flat=True))
            to_add = [ReservationItem(reservation=resv, asset_id=a) for a in assigned if a not in existing]
            if to_add:
                ReservationItem.objects.bulk_create(to_add, ignore_conflicts=True)
            _mark_assets_state(assigned, AssetState.RESERVADO)
        return Response(ReservationReadSerializer(resv).data)

    @action(detail=True, methods=["post"], url_path="reject")
    @transaction.atomic
    def reject(self, request, pk=None):
        resv: Reservation = self.get_object()
        if resv.status != ReservationStatus.PENDIENTE:
            raise ValidationError("Sólo reservas PENDIENTE pueden rechazarse.")
        payload = ReservationActionSerializer(data=request.data); payload.is_valid(raise_exception=True)
        resv.status = ReservationStatus.RECHAZADA
        resv.notes = (resv.notes + (" · " + payload.validated_data.get("notes", ""))).strip()
        resv.save(update_fields=["status", "notes", "updated_at"])
        return Response(ReservationReadSerializer(resv).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    @transaction.atomic
    def cancel(self, request, pk=None):
        resv: Reservation = self.get_object()
        if resv.status not in (ReservationStatus.PENDIENTE, ReservationStatus.APROBADA):
            raise ValidationError("Sólo reservas PENDIENTE/APROBADA pueden cancelarse.")
        payload = ReservationActionSerializer(data=request.data); payload.is_valid(raise_exception=True)
        resv.status = ReservationStatus.CANCELADA
        resv.notes = (resv.notes + (" · " + payload.validated_data.get("notes", ""))).strip()
        resv.save(update_fields=["status", "notes", "updated_at"])
        asset_ids = list(ReservationItem.objects.filter(reservation=resv).values_list("asset_id", flat=True))
        _mark_assets_state(asset_ids, AssetState.DISPONIBLE)
        return Response(ReservationReadSerializer(resv).data)

    @action(detail=True, methods=["post"], url_path="expire")
    @transaction.atomic
    def expire(self, request, pk=None):
        resv: Reservation = self.get_object()
        if resv.status not in (ReservationStatus.PENDIENTE, ReservationStatus.APROBADA):
            raise ValidationError("Sólo reservas PENDIENTE/APROBADA pueden expirar.")
        resv.status = ReservationStatus.VENCIDA
        resv.save(update_fields=["status", "updated_at"])
        asset_ids = list(ReservationItem.objects.filter(reservation=resv).values_list("asset_id", flat=True))
        _mark_assets_state(asset_ids, AssetState.DISPONIBLE)
        return Response(ReservationReadSerializer(resv).data)

    @action(detail=True, methods=["post"], url_path="allocate")
    @transaction.atomic
    def allocate(self, request, pk=None):
        resv: Reservation = self.get_object()
        if resv.status not in (ReservationStatus.PENDIENTE, ReservationStatus.APROBADA):
            raise ValidationError("Sólo reservas PENDIENTE/APROBADA pueden asignar activos.")
        payload = ReservationActionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        asset_ids = payload.validated_data.get("asset_ids") or []
        try:
            assigned = AllocationEngine.allocate_for_reservation(resv, asset_ids)
        except ValueError as e:
            raise ValidationError(str(e))
        ReservationItem.objects.filter(reservation=resv).exclude(asset_id__in=assigned).delete()
        existing = set(ReservationItem.objects.filter(reservation=resv).values_list("asset_id", flat=True))
        to_add = [ReservationItem(reservation=resv, asset_id=a) for a in assigned if a not in existing]
        if to_add:
            ReservationItem.objects.bulk_create(to_add, ignore_conflicts=True)
        _mark_assets_state(assigned, AssetState.RESERVADO)
        return Response(ReservationReadSerializer(resv).data)

    # -------- Extras con services --------
    @action(detail=False, methods=["post"], url_path="check-availability")
    def check_availability(self, request):
        asset_ids = request.data.get("asset_ids") or []
        start, end = request.data.get("start"), request.data.get("end")
        if not asset_ids or not start or not end:
            raise ValidationError("Debes enviar asset_ids, start y end.")
        start_dt, end_dt = _parse_iso_dt(start), _parse_iso_dt(end)
        ok = AvailabilityService.assets_available_between(asset_ids, start_dt, end_dt)
        return Response({"available": bool(ok)})

    @action(detail=True, methods=["get"], url_path="suggest")
    def suggest(self, request, pk=None):
        resv: Reservation = self.get_object()
        try:
            suggested = AllocationEngine.allocate_for_reservation(resv, asset_ids=None)
        except ValueError as e:
            raise ValidationError(str(e))
        data = AssetReadSerializer(Asset.objects.filter(id__in=suggested), many=True).data
        return Response({"suggested": data})


# ==========================================
# Préstamos
# ==========================================
class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.select_related("borrower", "reservation").prefetch_related("items__asset")
    permission_classes = [LoanPermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = LoanFilter
    search_fields = ("borrower__username", "condition_notes")
    ordering_fields = ("status", "delivered_at", "due_at", "returned_at")
    ordering = ("-created_at",)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return LoanWriteSerializer
        return LoanReadSerializer

    @action(detail=True, methods=["post"], url_path="deliver")
    @transaction.atomic
    def deliver(self, request, pk=None):
        loan: Loan = self.get_object()
        payload = LoanDeliverSerializer(data=request.data); payload.is_valid(raise_exception=True)
        try:
            LoanService.deliver(
                loan,
                LoanDeliverPayload(
                    delivered_at=payload.validated_data["delivered_at"],
                    due_at=payload.validated_data["due_at"],
                    items=payload.validated_data.get("items") or [],
                )
            )
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(LoanReadSerializer(loan).data)

    @action(detail=True, methods=["post"], url_path="return")
    @transaction.atomic
    def return_(self, request, pk=None):
        loan: Loan = self.get_object()
        payload = LoanReturnSerializer(data=request.data); payload.is_valid(raise_exception=True)
        try:
            LoanService.return_(
                loan,
                LoanReturnPayload(
                    returned_at=payload.validated_data["returned_at"],
                    items=payload.validated_data.get("items") or [],
                )
            )
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(LoanReadSerializer(loan).data)

    @action(detail=True, methods=["post"], url_path="extend")
    @transaction.atomic
    def extend(self, request, pk=None):
        loan: Loan = self.get_object()
        new_due = request.data.get("due_at")
        if not new_due:
            raise ValidationError("Falta 'due_at'.")
        try:
            LoanService.extend(loan, _parse_iso_dt(new_due))
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(LoanReadSerializer(loan).data)

    @action(detail=True, methods=["post"], url_path="fine")
    @transaction.atomic
    def fine(self, request, pk=None):
        loan: Loan = self.get_object()
        amount = request.data.get("amount")
        try:
            amount = float(amount)
        except Exception:
            raise ValidationError("'amount' debe ser numérico.")
        loan.fine_amount = amount
        loan.save(update_fields=["fine_amount", "updated_at"])
        return Response(LoanReadSerializer(loan).data)

    @action(detail=True, methods=["post"], url_path="lost")
    @transaction.atomic
    def lost(self, request, pk=None):
        loan: Loan = self.get_object()
        try:
            LoanService.mark_lost(loan)
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(LoanReadSerializer(loan).data)

    @action(detail=True, methods=["post"], url_path="close")
    @transaction.atomic
    def close(self, request, pk=None):
        loan: Loan = self.get_object()
        try:
            LoanService.close(loan)
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(LoanReadSerializer(loan).data)


# ==========================================
# Mantenimiento
# ==========================================
class MaintenanceTicketViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceTicket.objects.select_related("asset", "opened_by", "assigned_to", "supplier")
    serializer_class = MaintenanceTicketSerializer
    permission_classes = [MaintenancePermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = MaintenanceFilter
    search_fields = ("title", "asset__code", "description")
    ordering_fields = ("status", "priority", "opened_at", "closed_at")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="start")
    @transaction.atomic
    def start(self, request, pk=None):
        t: MaintenanceTicket = self.get_object()
        try:
            MaintenanceService.start(t, assigned_to=request.data.get("assigned_to", None))
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(MaintenanceTicketSerializer(t).data)

    @action(detail=True, methods=["post"], url_path="hold")
    @transaction.atomic
    def hold(self, request, pk=None):
        t: MaintenanceTicket = self.get_object()
        try:
            MaintenanceService.hold(t)
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(MaintenanceTicketSerializer(t).data)

    @action(detail=True, methods=["post"], url_path="close")
    @transaction.atomic
    def close(self, request, pk=None):
        t: MaintenanceTicket = self.get_object()
        try:
            MaintenanceService.close(t, cost=request.data.get("cost", None))
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(MaintenanceTicketSerializer(t).data)


# ==========================================
# Incidentes
# ==========================================
class IncidentViewSet(viewsets.ModelViewSet):
    queryset = Incident.objects.select_related("asset", "consumable", "reported_by", "related_loan")
    serializer_class = IncidentSerializer
    permission_classes = [IncidentPermission]
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = IncidentFilter
    search_fields = ("title", "description", "reported_by__username")
    ordering_fields = ("severity", "status", "occurred_at", "created_at")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="close")
    @transaction.atomic
    def close(self, request, pk=None):
        inc: Incident = self.get_object()
        if inc.status == "CLO":
            raise ValidationError("El incidente ya está cerrado.")
        inc.status = "CLO"
        inc.save(update_fields=["status", "updated_at"])
        return Response(IncidentSerializer(inc).data)


# ==========================================
# Adjuntos
# ==========================================
class AttachmentViewSet(viewsets.ModelViewSet):
    queryset = Attachment.objects.select_related("content_type")
    serializer_class = AttachmentSerializer
    permission_classes = [AuthenticatedReadOnlyOrStaffWrite]
    search_fields = ("title", "notes",)
    ordering_fields = ("created_at",)
    ordering = ("-created_at",)

    def perform_create(self, serializer):
        # validación rápida del content_object
        ct_id = self.request.data.get("content_type")
        obj_id = self.request.data.get("object_id")
        if not (ct_id and obj_id):
            raise ValidationError("Debe indicar content_type y object_id.")
        try:
            ct = ContentType.objects.get(id=ct_id)
            model = ct.model_class()
            if not model.objects.filter(id=obj_id).exists():
                raise NotFound("Objeto destino no existe.")
        except ContentType.DoesNotExist:
            raise NotFound("content_type inválido.")
        serializer.save()


# ==========================================
# Auditorías
# ==========================================
class AuditSessionViewSet(viewsets.ModelViewSet):
    queryset = AuditSession.objects.select_related("location", "room", "started_by").prefetch_related("entries__asset")
    serializer_class = AuditSessionSerializer
    permission_classes = [AuditPermission]
    search_fields = ("notes", "started_by__username")
    ordering_fields = ("started_at", "status")
    ordering = ("-started_at",)

    @action(detail=True, methods=["post"], url_path="load-entries")
    @transaction.atomic
    def load_entries(self, request, pk=None):
        session: AuditSession = self.get_object()
        if not isinstance(request.data, list):
            raise ValidationError("Envía una lista de resultados.")
        try:
            created, updated = AuditService.load_entries(session, request.data)
        except ValueError as e:
            raise ValidationError(str(e))
        return Response({"created": created, "updated": updated})

    @action(detail=True, methods=["post"], url_path="close")
    @transaction.atomic
    def close(self, request, pk=None):
        session: AuditSession = self.get_object()
        try:
            AuditService.close(session)
        except ValueError as e:
            raise ValidationError(str(e))
        return Response(AuditSessionSerializer(session).data)
