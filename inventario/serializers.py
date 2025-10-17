
# apps/inventario/serializers.py
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.db import transaction
from rest_framework import serializers

from .models import *
from .validators import *


# =========================================================
# Helpers
# =========================================================
def _bool(v: Any) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}

def _call_availability_service_or_none(method: str, *args, **kwargs):
    try:
        from .services import AvailabilityService
        fn = getattr(AvailabilityService, method, None)
        if fn:
            return fn(*args, **kwargs)
    except Exception:
        pass
    return None


# =========================================================
# Catálogos
# =========================================================
class AssetCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetCategory
        fields = ["id", "code", "name", "description", "track_serial", "created_at", "updated_at"]


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact", "email", "phone", "warranty_months_default",
                  "created_at", "updated_at"]


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ["id", "name", "building", "notes", "active", "created_at", "updated_at"]


# =========================================================
# Assets
# =========================================================
class AssetReadSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    state_label = serializers.CharField(source="get_state_display", read_only=True)
    room_label = serializers.SerializerMethodField()
    location_label = serializers.CharField(source="location.__str__", read_only=True)
    warranty_days_left = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            "id", "category", "category_name",
            "code", "serial_number",
            "brand", "model", "description",
            "room", "room_label", "location", "location_label",
            "assigned_to", "assigned_course",
            "supplier", "supplier_name", "purchase_date", "warranty_end", "purchase_cost",
            "state", "state_label", "is_active", "notes",
            "warranty_days_left",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_room_label(self, obj):
        return str(obj.room) if obj.room_id else None

    def get_warranty_days_left(self, obj):
        if not obj.warranty_end:
            return None
        return (obj.warranty_end - date.today()).days


class AssetWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = [
            "id", "category", "code", "serial_number",
            "brand", "model", "description",
            "room", "location",
            "assigned_to", "assigned_course",
            "supplier", "purchase_date", "warranty_end", "purchase_cost",
            "state", "is_active", "notes",
        ]

    def validate(self, attrs):
        room = attrs.get("room", getattr(self.instance, "room", None))
        location = attrs.get("location", getattr(self.instance, "location", None))
        validate_asset_location_exclusive(room, location)

        purchase = attrs.get("purchase_date", getattr(self.instance, "purchase_date", None))
        warranty_end = attrs.get("warranty_end", getattr(self.instance, "warranty_end", None))
        validate_warranty_dates(purchase, warranty_end)

        cat = attrs.get("category", getattr(self.instance, "category", None))
        serial = attrs.get("serial_number", getattr(self.instance, "serial_number", None))
        if cat and serial:
            validate_unique_serial_if_required(cat, serial)

        new_state = attrs.get("state", getattr(self.instance, "state", None))
        if self.instance and new_state:
            validate_asset_can_change_state(self.instance, new_state)

        return attrs


# ============ Operaciones en lote ============
class AssetBulkItemSerializer(serializers.Serializer):
    category = serializers.PrimaryKeyRelatedField(queryset=AssetCategory.objects.all())
    code = serializers.CharField()
    serial_number = serializers.CharField(allow_null=True, allow_blank=True, required=False)
    brand = serializers.CharField(required=False, allow_blank=True)
    model = serializers.CharField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    supplier = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.all(), required=False, allow_null=True)
    purchase_date = serializers.DateField(required=False, allow_null=True)
    warranty_end = serializers.DateField(required=False, allow_null=True)
    purchase_cost = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=Decimal("0.00"))

    def validate(self, attrs):
        pd = attrs.get("purchase_date")
        we = attrs.get("warranty_end")
        validate_warranty_dates(pd, we)

        cat = attrs.get("category")
        serial = attrs.get("serial_number") or None
        if cat and serial:
            validate_unique_serial_if_required(cat, serial)
        return attrs


# =========================================================
# Consumibles + movimientos
# =========================================================
class ConsumableReadSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    location_label = serializers.CharField(source="location.__str__", read_only=True)
    room_label = serializers.SerializerMethodField()
    below_min = serializers.BooleanField(read_only=True)

    class Meta:
        model = Consumable
        fields = [
            "id", "sku", "name", "unit", "stock", "min_stock",
            "supplier", "supplier_name",
            "location", "location_label", "room", "room_label",
            "notes", "below_min", "created_at", "updated_at"
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_room_label(self, obj):
        return str(obj.room) if obj.room_id else None


class ConsumableWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Consumable
        fields = ["id", "sku", "name", "unit", "stock", "min_stock",
                  "supplier", "location", "room", "notes"]


class StockMovementSerializer(serializers.ModelSerializer):
    consumable_name = serializers.CharField(source="consumable.name", read_only=True)

    class Meta:
        model = StockMovement
        fields = ["id", "consumable", "consumable_name", "movement_type", "quantity", "user", "reason",
                  "created_at"]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        cons = attrs.get("consumable")
        mt = attrs.get("movement_type")
        qty = attrs.get("quantity")
        validate_stock_movement(mt, qty, cons)
        return attrs


# =========================================================
# Reservas
# =========================================================
class ReservationItemSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_state = serializers.CharField(source="asset.get_state_display", read_only=True)

    class Meta:
        model = ReservationItem
        fields = ["id", "reservation", "asset", "asset_code", "asset_state"]


class ReservationReadSerializer(serializers.ModelSerializer):
    requested_by_username = serializers.CharField(source="requested_by.username", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    items = ReservationItemSerializer(many=True, read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id", "requested_by", "requested_by_username", "course",
            "start", "end", "status", "status_label",
            "notes", "items", "created_at", "updated_at"
        ]
        read_only_fields = ["created_at", "updated_at"]


class ReservationWriteSerializer(serializers.ModelSerializer):
    asset_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = Reservation
        fields = ["id", "requested_by", "course", "start", "end", "status", "notes", "asset_ids"]

    def validate(self, attrs):
        st = attrs.get("start", getattr(self.instance, "start", None))
        en = attrs.get("end", getattr(self.instance, "end", None))
        validate_reservation_range(st, en)

        asset_ids = self.initial_data.get("asset_ids")
        if asset_ids:
            ensure_assets_available_between(
                asset_ids, st, en,
                ignore_reservation_id=getattr(self.instance, "id", None),
                ignore_loans=True, 
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        asset_ids = validated_data.pop("asset_ids", [])
        obj = super().create(validated_data)
        if asset_ids:
            items = [ReservationItem(reservation=obj, asset_id=a) for a in asset_ids]
            ReservationItem.objects.bulk_create(items, ignore_conflicts=True)
        return obj

    @transaction.atomic
    def update(self, instance, validated_data):
        asset_ids = validated_data.pop("asset_ids", None)
        obj = super().update(instance, validated_data)
        if asset_ids is not None:
            ReservationItem.objects.filter(reservation=obj).exclude(asset_id__in=asset_ids).delete()
            existing = set(ReservationItem.objects.filter(reservation=obj).values_list("asset_id", flat=True))
            to_add = [ReservationItem(reservation=obj, asset_id=a) for a in asset_ids if a not in existing]
            if to_add:
                ReservationItem.objects.bulk_create(to_add, ignore_conflicts=True)
        return obj


# =========================================================
# Préstamos
# =========================================================
class LoanItemSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)

    class Meta:
        model = LoanItem
        fields = ["id", "loan", "asset", "asset_code", "condition_out", "condition_in"]


class LoanReadSerializer(serializers.ModelSerializer):
    borrower_username = serializers.CharField(source="borrower.username", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    items = LoanItemSerializer(many=True, read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id", "reservation", "borrower",
            "delivered_at", "due_at", "returned_at",
            "status", "status_label", "condition_notes", "fine_amount",
            "items", "created_at", "updated_at"
        ]
        read_only_fields = ["created_at", "updated_at"]


class LoanWriteSerializer(serializers.ModelSerializer):
    items = LoanItemSerializer(many=True, required=False)

    class Meta:
        model = Loan
        fields = [
            "id", "reservation", "borrower",
            "delivered_at", "due_at", "returned_at",
            "status", "condition_notes", "fine_amount",
            "items"
        ]

    def validate(self, attrs):
        dl = attrs.get("delivered_at", getattr(self.instance, "delivered_at", None))
        due = attrs.get("due_at", getattr(self.instance, "due_at", None))
        if dl and due:
            validate_loan_range(dl, due)

        items = self.initial_data.get("items") or []
        asset_ids = [i.get("asset") for i in items if i.get("asset")]
        if asset_ids and dl and due:
            ensure_assets_available_between(asset_ids, dl, due, ignore_loans=False)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        obj = super().create(validated_data)
        for it in items_data:
            LoanItem.objects.create(loan=obj, **it)
        return obj

    @transaction.atomic
    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        obj = super().update(instance, validated_data)
        if items_data is not None:
            LoanItem.objects.filter(loan=obj).delete()
            for it in items_data:
                LoanItem.objects.create(loan=obj, **it)
        return obj


# =========================================================
# Mantenimiento e Incidentes
# =========================================================
class MaintenanceTicketSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    opened_by_username = serializers.CharField(source="opened_by.username", read_only=True)
    assigned_to_username = serializers.CharField(source="assigned_to.username", read_only=True)

    class Meta:
        model = MaintenanceTicket
        fields = [
            "id", "asset", "asset_code", "title", "description",
            "status", "status_label", "priority", "priority_label",
            "opened_by", "opened_by_username", "assigned_to", "assigned_to_username",
            "supplier", "opened_at", "closed_at", "cost",
            "created_at", "updated_at"
        ]
        read_only_fields = ["created_at", "updated_at"]


class IncidentSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    consumable_name = serializers.CharField(source="consumable.name", read_only=True)
    reported_by_username = serializers.CharField(source="reported_by.username", read_only=True)

    class Meta:
        model = Incident
        fields = [
            "id", "asset", "asset_code", "consumable", "consumable_name",
            "reported_by", "reported_by_username", "related_loan",
            "severity", "status", "title", "description", "occurred_at",
            "created_at", "updated_at"
        ]
        read_only_fields = ["created_at", "updated_at"]


# =========================================================
# Adjuntos
# =========================================================
class AttachmentSerializer(serializers.ModelSerializer):
    content_object_str = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = ["id", "content_type", "object_id", "content_object_str", "file", "title", "notes", "created_at"]
        read_only_fields = ["created_at"]

    def get_content_object_str(self, obj):
        try:
            return str(obj.content_object)
        except Exception:
            return f"{obj.content_type_id}:{obj.object_id}"


# =========================================================
# Auditorías
# =========================================================
class AuditEntrySerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)

    class Meta:
        model = AuditEntry
        fields = ["id", "session", "asset", "asset_code", "found", "location_mismatch", "notes", "created_at"]
        read_only_fields = ["created_at"]


class AuditSessionSerializer(serializers.ModelSerializer):
    started_by_username = serializers.CharField(source="started_by.username", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    room_label = serializers.SerializerMethodField()
    entries = AuditEntrySerializer(many=True, read_only=True)

    class Meta:
        model = AuditSession
        fields = [
            "id", "location", "room", "room_label",
            "started_by", "started_by_username",
            "status", "status_label",
            "started_at", "closed_at", "notes",
            "entries",
            "created_at", "updated_at"
        ]
    def get_room_label(self, obj):
        return str(obj.room) if obj.room_id else None


# =========================================================
# Serializadores “command-like” (acciones habituales)
# =========================================================
class ReservationActionSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)
    asset_ids = serializers.ListField(child=serializers.IntegerField(), required=False)


class LoanDeliverSerializer(serializers.Serializer):
    delivered_at = serializers.DateTimeField()
    due_at = serializers.DateTimeField()
    items = LoanItemSerializer(many=True, required=False)

    def validate(self, attrs):
        validate_loan_range(attrs["delivered_at"], attrs["due_at"])
        return attrs


class LoanReturnSerializer(serializers.Serializer):
    returned_at = serializers.DateTimeField()
    items = LoanItemSerializer(many=True, required=False)


class StockBatchSerializer(serializers.Serializer):
    consumable = serializers.PrimaryKeyRelatedField(queryset=Consumable.objects.all())
    movement_type = serializers.ChoiceField(choices=MovementType.choices)
    quantity = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(required=False, allow_blank=True)

    def to_movement(self, user):
        return StockMovement(
            consumable=self.validated_data["consumable"],
            movement_type=self.validated_data["movement_type"],
            quantity=self.validated_data["quantity"],
            user=user,
            reason=self.validated_data.get("reason", ""),
        )
