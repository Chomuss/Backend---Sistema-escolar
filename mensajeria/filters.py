import django_filters
from django.db.models import Q

from .models import Message, Thread


class ThreadFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    created_from = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_to   = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="lte")
    last_from    = django_filters.DateTimeFilter(field_name="last_message_at", lookup_expr="gte")
    last_to      = django_filters.DateTimeFilter(field_name="last_message_at", lookup_expr="lte")
    type = django_filters.CharFilter(field_name="type")

    class Meta:
        model = Thread
        fields = ["type", "created_by"]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            Q(title__icontains=value) |
            Q(created_by__username__icontains=value) |
            Q(messages__body__icontains=value)
        ).distinct()

class MessageFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    sent_from = django_filters.DateTimeFilter(field_name="sent_at", lookup_expr="gte")
    sent_to   = django_filters.DateTimeFilter(field_name="sent_at", lookup_expr="lte")
    has_attachments = django_filters.BooleanFilter(field_name="has_attachments")

    class Meta:
        model = Message
        fields = ["thread", "sender", "visibility"]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            Q(body__icontains=value) |
            Q(sender__username__icontains=value)
        )
