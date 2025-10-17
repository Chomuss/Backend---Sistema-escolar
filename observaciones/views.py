from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .filters import ActionFilter, FollowUpFilter, ObservationFilter
from .models import Action, FollowUp, Observation
from .permissions import CanEditObservation, CanShareWithGuardians, CanViewObservation
from .serializers import (
    ActionComplianceSerializer,
    ActionReadSerializer,
    ActionWriteSerializer,
    AddTagsSerializer,
    CloseObservationSerializer,
    FollowUpReadSerializer,
    FollowUpStatusSerializer,
    FollowUpWriteSerializer,
    ObservationReadSerializer,
    ObservationWriteSerializer,
    RemoveTagsSerializer,
    ShareWithGuardiansSerializer,
    UploadAttachmentsSerializer,
)
from .services.export import render_observation_html
from .services.logic import queryset_for_user


class ObservationViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, CanViewObservation, CanEditObservation]
    filterset_class = ObservationFilter
    search_fields = ("title", "summary", "author__username")
    ordering_fields = ("occurred_at", "created_at", "severity", "status")

    def get_queryset(self):
        return queryset_for_user(self.request.user).select_related("author", "coauthor", "course", "student").prefetch_related(
            "tags", "attachments", "followups", "actions", "referrals", "share_logs"
        )

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ObservationWriteSerializer
        return ObservationReadSerializer

    # ----- acciones de dominio -----
    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        obs = self.get_object()
        s = CloseObservationSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="share", permission_classes=[IsAuthenticated, CanShareWithGuardians])
    def share(self, request, pk=None):
        obs = self.get_object()
        s = ShareWithGuardiansSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="tags/add")
    def add_tags(self, request, pk=None):
        obs = self.get_object()
        s = AddTagsSerializer(data=request.data, context={"observation": obs})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="tags/remove")
    def remove_tags(self, request, pk=None):
        obs = self.get_object()
        s = RemoveTagsSerializer(data=request.data, context={"observation": obs})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="attachments/upload")
    def upload_attachments(self, request, pk=None):
        obs = self.get_object()
        s = UploadAttachmentsSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="export")
    def export(self, request, pk=None):
        obs = self.get_object()
        can_view_sensitive = request.user.is_staff or obs.author_id == request.user.id
        html = render_observation_html(observation=obs, can_view_sensitive=can_view_sensitive)
        return Response({"html": html})


class FollowUpViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filterset_class = FollowUpFilter
    search_fields = ("title", "notes")
    ordering_fields = ("due_at", "created_at", "status")

    def get_queryset(self):
        qs_obs = queryset_for_user(self.request.user).values_list("id", flat=True)
        return FollowUp.objects.filter(observation_id__in=list(qs_obs)).select_related("observation", "responsible")

    def get_serializer_class(self):
        if self.action in {"create"}:
            return FollowUpWriteSerializer
        return FollowUpReadSerializer

    def perform_create(self, serializer):
        obs_id = self.request.data.get("observation")
        obs = get_object_or_404(Observation, pk=obs_id)
        self.check_object_permissions(self.request, obs)  # aplica CanViewObservation/CanEditObservation vía ObservationViewSet?
        obj = serializer.save(context={"observation": obs})
        self.instance = obj

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        f = self.get_object()
        s = FollowUpStatusSerializer(data=request.data, context={"followup": f})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(FollowUpReadSerializer(obj).data)


class ActionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filterset_class = ActionFilter
    search_fields = ("description",)
    ordering_fields = ("due_at", "created_at", "type")

    def get_queryset(self):
        qs_obs = queryset_for_user(self.request.user).values_list("id", flat=True)
        return Action.objects.filter(observation_id__in=list(qs_obs)).select_related("observation", "responsible")

    def get_serializer_class(self):
        if self.action in {"create"}:
            return ActionWriteSerializer
        return ActionReadSerializer

    def perform_create(self, serializer):
        obs_id = self.request.data.get("observation")
        obs = get_object_or_404(Observation, pk=obs_id)
        obj = serializer.save(context={"observation": obs})
        self.instance = obj

    @action(detail=True, methods=["post"], url_path="compliance")
    def set_compliance(self, request, pk=None):
        a = self.get_object()
        s = ActionComplianceSerializer(data=request.data, context={"action": a})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(ActionReadSerializer(obj).data)
