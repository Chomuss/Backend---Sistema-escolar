# observaciones/filters.py
from __future__ import annotations

import django_filters as filters
from django.db.models import Q

from .choices import Compliance, FollowUpStatus, ObservationStatus
from .models import Action, FollowUp, Observation


class ObservationFilter(filters.FilterSet):
    # Texto libre en título/resumen/detalles
    q = filters.CharFilter(method="search", label="Buscar")

    # Rangos de fecha del hecho
    occurred_from = filters.DateTimeFilter(field_name="occurred_at", lookup_expr="gte")
    occurred_to   = filters.DateTimeFilter(field_name="occurred_at", lookup_expr="lte")

    # IMPORTANTE: usar *_id para evitar seguir relaciones con FKs definidos por cadena
    student  = filters.NumberFilter(field_name="student_id")
    course   = filters.NumberFilter(field_name="course_id")
    author   = filters.NumberFilter(field_name="author_id")
    coauthor = filters.NumberFilter(field_name="coauthor_id")

    # Choices/Enums (campos locales, no relaciones)
    status   = filters.MultipleChoiceFilter(field_name="status", choices=ObservationStatus.choices)
    type     = filters.MultipleChoiceFilter(field_name="type", choices=Observation._meta.get_field("type").choices)
    severity = filters.MultipleChoiceFilter(field_name="severity", choices=Observation._meta.get_field("severity").choices)

    shared_with_guardians = filters.BooleanFilter(field_name="shared_with_guardians")

    class Meta:
        model = Observation
        # ¡Muy importante! No dejes que django-filters auto-genere filtros
        fields = []  # usamos sólo los declarados arriba

    def search(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            Q(title__icontains=value) |
            Q(summary__icontains=value) |
            Q(details__icontains=value)
        )


class FollowUpFilter(filters.FilterSet):
    # Rango de vencimiento
    due_from = filters.DateTimeFilter(field_name="due_at", lookup_expr="gte")
    due_to   = filters.DateTimeFilter(field_name="due_at", lookup_expr="lte")

    # Evitar relaciones: usar *_id
    observation = filters.NumberFilter(field_name="observation_id")
    responsible = filters.NumberFilter(field_name="responsible_id")

    status = filters.MultipleChoiceFilter(field_name="status", choices=FollowUpStatus.choices)

    class Meta:
        model = FollowUp
        fields = []  # explícitos arriba


class ActionFilter(filters.FilterSet):
    due_from = filters.DateTimeFilter(field_name="due_at", lookup_expr="gte")
    due_to   = filters.DateTimeFilter(field_name="due_at", lookup_expr="lte")

    observation = filters.NumberFilter(field_name="observation_id")
    responsible = filters.NumberFilter(field_name="responsible_id")

    compliance = filters.MultipleChoiceFilter(field_name="compliance", choices=Compliance.choices)

    class Meta:
        model = Action
        fields = []  # explícitos arriba
