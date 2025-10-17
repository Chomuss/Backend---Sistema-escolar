from __future__ import annotations

from datetime import datetime

import django_filters as df
from django.utils.dateparse import parse_datetime

from .models import (
    Asset,
    AssetState,
    Consumable,
    Incident,
    IncidentSeverity,
    Loan,
    LoanStatus,
    MaintenanceStatus,
    MaintenanceTicket,
    Reservation,
    ReservationStatus,
)


def _parse_dt(value: str):
    if not value:
        return None
    dt = parse_datetime(value)
    if dt is None:
        try:
            dt = datetime.fromisoformat(value)
        except Exception:
            return None
    return dt

# ======================
# Assets
# ======================
class AssetFilter(df.FilterSet):
    category = df.NumberFilter(field_name="category_id")
    state = df.ChoiceFilter(choices=AssetState.choices)
    room = df.NumberFilter(field_name="room_id")
    location = df.NumberFilter(field_name="location_id")
    supplier = df.NumberFilter(field_name="supplier_id")
    assigned_to = df.NumberFilter(field_name="assigned_to_id")
    assigned_course = df.NumberFilter(field_name="assigned_course_id")

    # disponibilidad por rango (usa AvailabilityService si existe)
    available_start = df.CharFilter(method="filter_available_between")
    available_end = df.CharFilter(method="filter_available_between")

    class Meta:
        model = Asset
        fields = ["category", "state", "room", "location", "supplier", "assigned_to", "assigned_course", "available_start", "available_end"]

    def filter_available_between(self, queryset, name, value):
        start = _parse_dt(self.data.get("available_start"))
        end = _parse_dt(self.data.get("available_end"))
        if not (start and end):
            return queryset
        try:
            from .services import AvailabilityService
        except Exception:
            return queryset  # si no hay servicio, no filtramos

        ids = []
        for a in queryset.only("id", "state")[:1000]:  # límite de seguridad
            if a.state in (AssetState.MANTENIMIENTO, AssetState.BAJA):
                continue
            if AvailabilityService.asset_is_available_between(a.id, start, end):
                ids.append(a.id)
        return queryset.filter(id__in=ids)

# ======================
# Consumibles
# ======================
class ConsumableFilter(df.FilterSet):
    supplier = df.NumberFilter(field_name="supplier_id")
    location = df.NumberFilter(field_name="location_id")
    room = df.NumberFilter(field_name="room_id")
    below_min = df.BooleanFilter(method="filter_below_min")

    class Meta:
        model = Consumable
        fields = ["supplier", "location", "room", "below_min"]

    def filter_below_min(self, qs, name, value: bool):
        if value is None:
            return qs
        return qs.filter(stock__lte=df.widgets.NumberInput().value_from_datadict({}, {}, "") if False else df.filters.F().field) if False else (qs.filter(stock__lte=df.models.F("min_stock")) if value else qs.filter(stock__gt=df.models.F("min_stock")))

# ======================
# Reservas
# ======================
class ReservationFilter(df.FilterSet):
    requested_by = df.NumberFilter(field_name="requested_by_id")
    course = df.NumberFilter(field_name="course_id")
    status = df.ChoiceFilter(choices=ReservationStatus.choices)
    start_after = df.CharFilter(method="filter_start_after")
    end_before = df.CharFilter(method="filter_end_before")

    class Meta:
        model = Reservation
        fields = ["requested_by", "course", "status", "start_after", "end_before"]

    def filter_start_after(self, qs, name, value):
        dt = _parse_dt(value)
        return qs.filter(start__gte=dt) if dt else qs

    def filter_end_before(self, qs, name, value):
        dt = _parse_dt(value)
        return qs.filter(end__lte=dt) if dt else qs

# ======================
# Préstamos
# ======================
class LoanFilter(df.FilterSet):
    borrower = df.NumberFilter(field_name="borrower_id")
    status = df.ChoiceFilter(choices=LoanStatus.choices)
    delivered_after = df.CharFilter(method="filter_delivered_after")
    due_before = df.CharFilter(method="filter_due_before")
    returned_after = df.CharFilter(method="filter_returned_after")

    class Meta:
        model = Loan
        fields = ["borrower", "status", "delivered_after", "due_before", "returned_after"]

    def filter_delivered_after(self, qs, name, value):
        dt = _parse_dt(value)
        return qs.filter(delivered_at__gte=dt) if dt else qs

    def filter_due_before(self, qs, name, value):
        dt = _parse_dt(value)
        return qs.filter(due_at__lte=dt) if dt else qs

    def filter_returned_after(self, qs, name, value):
        dt = _parse_dt(value)
        return qs.filter(returned_at__gte=dt) if dt else qs

# ======================
# Mantenimiento
# ======================
class MaintenanceFilter(df.FilterSet):
    asset = df.NumberFilter(field_name="asset_id")
    status = df.ChoiceFilter(choices=MaintenanceStatus.choices)
    priority = df.NumberFilter(field_name="priority")

    class Meta:
        model = MaintenanceTicket
        fields = ["asset", "status", "priority"]

# ======================
# Incidentes
# ======================
class IncidentFilter(df.FilterSet):
    asset = df.NumberFilter(field_name="asset_id")
    consumable = df.NumberFilter(field_name="consumable_id")
    reported_by = df.NumberFilter(field_name="reported_by_id")
    severity = df.ChoiceFilter(choices=IncidentSeverity.choices)
    status = df.CharFilter(field_name="status")

    class Meta:
        model = Incident
        fields = ["asset", "consumable", "reported_by", "severity", "status"]
