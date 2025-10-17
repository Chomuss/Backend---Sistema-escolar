# apps/usuarios/filters.py
from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import User


class UserFilter(django_filters.FilterSet):
    """
    Filtros útiles para listados de usuarios (admin/API):
    - q: búsqueda por username, email, nombre, rut, teléfonos
    - rangos por fechas (date_joined / last_login)
    - flags rápidos y choices
    - grupos por nombre (uno o varios, separados por coma)
    """
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    date_joined_from = django_filters.DateTimeFilter(field_name="date_joined", lookup_expr="gte")
    date_joined_to   = django_filters.DateTimeFilter(field_name="date_joined", lookup_expr="lte")
    last_login_from  = django_filters.DateTimeFilter(field_name="last_login", lookup_expr="gte")
    last_login_to    = django_filters.DateTimeFilter(field_name="last_login", lookup_expr="lte")

    group = django_filters.CharFilter(method="by_group", label="Grupo (nombre)")
    groups = django_filters.CharFilter(method="by_groups", label="Grupos (nombres separados por coma)")

    class Meta:
        model = User
        fields = {
            "is_active": ["exact"],
            "is_staff": ["exact"],
            "is_superuser": ["exact"],
            "is_teacher": ["exact"],
            "is_guardian": ["exact"],
            "is_staff_aux": ["exact"],
            "gender": ["exact"],
            "staff_area": ["exact"],
            "account_status": ["exact"],
            "contact_pref": ["exact"],
        }

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(username__icontains=v) |
            Q(email__icontains=v) |
            Q(first_name__icontains=v) |
            Q(last_name__icontains=v) |
            Q(rut__icontains=v) |
            Q(phone__icontains=v) |
            Q(alt_phone__icontains=v)
        ).distinct()

    def by_group(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(groups__name=value).distinct()

    def by_groups(self, queryset, name, value):
        if not value:
            return queryset
        names = [n.strip() for n in value.split(",") if n.strip()]
        if not names:
            return queryset
        return queryset.filter(groups__name__in=names).distinct()
