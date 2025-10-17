from __future__ import annotations

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .choices import ReadState
from .filters import NotificationFilter, SubscriptionFilter, TemplateFilter
from .models import Notification, Subscription, Template
from .permissions import IsRecipientOrAdmin, IsStaffOrReadOnly
from .serializers import (
    NotificationMarkReadSerializer,
    NotificationReadSerializer,
    SubscriptionReadSerializer,
    SubscriptionWriteSerializer,
    TemplateReadSerializer,
    TemplateWriteSerializer,
)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationReadSerializer
    filterset_class = NotificationFilter
    search_fields = ("event_key", "subject_rendered", "body_rendered")
    ordering_fields = ("created_at", "priority", "delivered_at", "read_at")

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user).order_by("-created_at")
        status_q = self.request.query_params.get("status")
        if status_q:
            qs = qs.filter(status=status_q)
        channel = self.request.query_params.get("channel")
        if channel:
            qs = qs.filter(channel=channel)
        read_state = self.request.query_params.get("read_state")
        if read_state:
            qs = qs.filter(read_state=read_state)
        return qs.select_related("recipient", "template")

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, IsRecipientOrAdmin])
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        s = NotificationMarkReadSerializer(data=request.data, context={"notification": notif})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=False, methods=["post"], url_path="mark-all-read", permission_classes=[IsAuthenticated])
    def mark_all_read(self, request):
        rows = Notification.objects.filter(recipient=request.user, read_state=ReadState.UNREAD)\
                                   .update(read_state=ReadState.READ)
        return Response({"updated": rows})


class SubscriptionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = Subscription.objects.all()
    filterset_class = SubscriptionFilter
    ordering_fields = ("created_at", "muted_until")

    def get_queryset(self):
        return Subscription.objects.filter(user=self.request.user).select_related("topic")

    def get_serializer_class(self):
        return SubscriptionWriteSerializer if self.action in {"create", "update", "partial_update"} else SubscriptionReadSerializer

    def perform_create(self, serializer):
        serializer.save()

    def perform_update(self, serializer):
        serializer.save()


class TemplateViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsStaffOrReadOnly]
    queryset = Template.objects.all().order_by("-updated_at")
    filterset_class = TemplateFilter
    search_fields = ("event_key", "subject")
    ordering_fields = ("updated_at", "version", "locale")
    
    def get_serializer_class(self):
        return TemplateWriteSerializer if self.action in {"create", "update", "partial_update"} else TemplateReadSerializer
