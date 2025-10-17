import django_filters

from .models import Notification, Subscription, Template


class NotificationFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    created_from = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_to   = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="lte")
    delivered_from = django_filters.DateTimeFilter(field_name="delivered_at", lookup_expr="gte")
    delivered_to   = django_filters.DateTimeFilter(field_name="delivered_at", lookup_expr="lte")
    eta_before   = django_filters.DateTimeFilter(field_name="eta", lookup_expr="lte")
    eta_after    = django_filters.DateTimeFilter(field_name="eta", lookup_expr="gte")
    priority_min = django_filters.NumberFilter(field_name="priority", lookup_expr="gte")
    priority_max = django_filters.NumberFilter(field_name="priority", lookup_expr="lte")

    class Meta:
        model = Notification
        fields = [
            "status", "channel", "severity", "priority", "read_state",
            "event_key", "category", "topic",
        ]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            django_filters.filters.Q(subject_rendered__icontains=value) |
            django_filters.filters.Q(body_rendered__icontains=value) |
            django_filters.filters.Q(event_key__icontains=value)
        )

class SubscriptionFilter(django_filters.FilterSet):
    class Meta:
        model = Subscription
        fields = ["event_key", "channel", "pref", "quiet_policy", "topic"]

class TemplateFilter(django_filters.FilterSet):
    class Meta:
        model = Template
        fields = ["event_key", "channel", "locale", "version", "active", "category"]
