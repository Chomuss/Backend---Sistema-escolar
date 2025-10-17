# apps/salas/filters.py
from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import Room, RoomClosure, RoomReservation


# =========================
# Rooms
# =========================
class RoomFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    building = django_filters.NumberFilter(field_name="building_id")
    building_code = django_filters.CharFilter(field_name="building__code", lookup_expr="iexact")
    type = django_filters.CharFilter(field_name="type", lookup_expr="in")            # "CLS,LPC"
    state = django_filters.CharFilter(field_name="state", lookup_expr="in")
    access_policy = django_filters.CharFilter(field_name="access_policy", lookup_expr="in")
    seating_layout = django_filters.CharFilter(field_name="seating_layout", lookup_expr="in")
    is_active = django_filters.BooleanFilter(field_name="is_active")
    floor = django_filters.NumberFilter(field_name="floor")
    capacity_min = django_filters.NumberFilter(method="by_capacity_min")
    capacity_max = django_filters.NumberFilter(method="by_capacity_max")
    features = django_filters.CharFilter(method="by_features_all", label="Features (ids separados por coma)")

    class Meta:
        model = Room
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(
            Q(code__icontains=v) | Q(name__icontains=v) |
            Q(building__code__icontains=v) | Q(building__name__icontains=v)
        )

    def by_capacity_min(self, qs, name, value):
        try:
            return qs.filter(capacity__gte=int(value))
        except Exception:
            return qs

    def by_capacity_max(self, qs, name, value):
        try:
            return qs.filter(capacity__lte=int(value))
        except Exception:
            return qs

    def by_features_all(self, qs, name, value):
        if not value:
            return qs
        try:
            ids = {int(x) for x in str(value).split(",") if x.strip().isdigit()}
        except Exception:
            return qs
        for fid in ids:
            qs = qs.filter(features__id=fid)
        return qs.distinct()


# =========================
# Reservations
# =========================
class ReservationFilter(django_filters.FilterSet):
    room = django_filters.NumberFilter(field_name="room_id")
    building = django_filters.NumberFilter(field_name="room__building_id")
    status = django_filters.CharFilter(field_name="status", lookup_expr="in")
    purpose = django_filters.CharFilter(field_name="purpose", lookup_expr="in")
    source = django_filters.CharFilter(field_name="source", lookup_expr="in")

    course = django_filters.NumberFilter(field_name="course_id")
    teacher = django_filters.NumberFilter(field_name="teacher_id")
    requested_by = django_filters.NumberFilter(field_name="requested_by_id")

    start_from = django_filters.DateTimeFilter(field_name="start", lookup_expr="gte")
    start_to   = django_filters.DateTimeFilter(field_name="start", lookup_expr="lte")
    end_from   = django_filters.DateTimeFilter(field_name="end", lookup_expr="gte")
    end_to     = django_filters.DateTimeFilter(field_name="end", lookup_expr="lte")

    overlaps_from = django_filters.DateTimeFilter(method="by_overlap_from")
    overlaps_to   = django_filters.DateTimeFilter(method="by_overlap_to")

    q = django_filters.CharFilter(method="search", label="Búsqueda")

    class Meta:
        model = RoomReservation
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(
            Q(title__icontains=v) | Q(description__icontains=v) |
            Q(room__code__icontains=v) | Q(room__name__icontains=v) |
            Q(room__building__code__icontains=v) | Q(room__building__name__icontains=v)
        )

    def by_overlap_from(self, qs, name, value):
        to = self.data.get("overlaps_to")
        if not to:
            return qs
        return qs.filter(Q(start__lt=to) & Q(end__gt=value))

    def by_overlap_to(self, qs, name, value):
        frm = self.data.get("overlaps_from")
        if not frm:
            return qs
        return qs.filter(Q(start__lt=value) & Q(end__gt=frm))


# =========================
# Closures
# =========================
class ClosureFilter(django_filters.FilterSet):
    room = django_filters.NumberFilter(field_name="room_id")
    building = django_filters.NumberFilter(field_name="room__building_id")
    reason = django_filters.CharFilter(field_name="reason", lookup_expr="in")
    start_from = django_filters.DateTimeFilter(field_name="start", lookup_expr="gte")
    start_to   = django_filters.DateTimeFilter(field_name="start", lookup_expr="lte")
    end_from   = django_filters.DateTimeFilter(field_name="end", lookup_expr="gte")
    end_to     = django_filters.DateTimeFilter(field_name="end", lookup_expr="lte")
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = RoomClosure
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(
            Q(title__icontains=v) | Q(description__icontains=v) |
            Q(room__code__icontains=v) | Q(room__name__icontains=v)
        )
