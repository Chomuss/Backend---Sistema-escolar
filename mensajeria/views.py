from __future__ import annotations

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .choices import ReceiptStatus
from .filters import ThreadFilter
from .models import Message, MessageReceipt, Thread
from .permissions import MessagePermissionMixin, ThreadPermissionMixin
from .serializers import (
    DraftReadSerializer,
    DraftWriteSerializer,
    MessageReadSerializer,
    MessageWriteSerializer,
    ThreadLeaveSerializer,
    ThreadMarkReadSerializer,
    ThreadParticipantsAddSerializer,
    ThreadParticipantsRemoveSerializer,
    ThreadReadSerializer,
    ThreadRenameSerializer,
    ThreadToggleSerializer,
    ThreadWriteSerializer,
)
from .services import DraftService, MessageService, QueryService, ThreadService

User = get_user_model()


# ======================================================
# Thread ViewSet
# ======================================================
class ThreadViewSet(ThreadPermissionMixin, viewsets.ModelViewSet):
    serializer_class = ThreadReadSerializer
    filterset_class = ThreadFilter
    search_fields = ("title", "created_by__username", "messages__body")
    ordering_fields = ("last_message_at", "created_at", "id")

    def get_queryset(self):
        user = self.request.user
        include_archived = self.request.query_params.get("include_archived") in {"1", "true", "True", "yes"}
        only_unread = self.request.query_params.get("only_unread") in {"1", "true", "True", "yes"}
        qs = QueryService.threads_for_user(user, include_archived=include_archived, only_unread=only_unread)

        pinned = self.request.query_params.get("pinned")
        if pinned is not None:
            flag = pinned in {"1", "true", "True", "yes"}
            qs = qs.filter(participants__user=user, participants__pinned=flag)

        ttype = self.request.query_params.get("type")
        if ttype:
            qs = qs.filter(type=ttype)

        return qs.distinct()

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ThreadWriteSerializer
        return ThreadReadSerializer

    def perform_create(self, serializer):
        self.instance = serializer.save()

    # ---------- Acciones administrativas ----------
    @action(detail=True, methods=["post"], url_path="rename")
    def rename(self, request, pk=None):
        thread = self.get_object()
        s = ThreadRenameSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        ThreadService.rename(request.user, thread, s.validated_data["title"])
        return Response({"ok": True, "title": thread.title})

    @action(detail=True, methods=["post"], url_path="add-participants")
    def add_participants(self, request, pk=None):
        thread = self.get_object()
        s = ThreadParticipantsAddSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        result = s.save()
        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="remove-participants")
    def remove_participants(self, request, pk=None):
        thread = self.get_object()
        s = ThreadParticipantsRemoveSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        result = s.save()
        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="leave")
    def leave(self, request, pk=None):
        thread = self.get_object()
        s = ThreadLeaveSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        result = s.save()
        return Response(result, status=status.HTTP_200_OK)

    # ---------- Preferencias del participante ----------
    @action(detail=True, methods=["post"], url_path="mute")
    def mute(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": True}, context={"request": request, "thread": thread, "action": "mute"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="unmute")
    def unmute(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": False}, context={"request": request, "thread": thread, "action": "unmute"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="archive")
    def archive(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": True}, context={"request": request, "thread": thread, "action": "archive"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="unarchive")
    def unarchive(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": False}, context={"request": request, "thread": thread, "action": "unarchive"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="pin")
    def pin(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": True}, context={"request": request, "thread": thread, "action": "pin"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="unpin")
    def unpin(self, request, pk=None):
        thread = self.get_object()
        s = ThreadToggleSerializer(data={"enabled": False}, context={"request": request, "thread": thread, "action": "unpin"})
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"ok": True})

    # ---------- Lecturas ----------
    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        thread = self.get_object()
        s = ThreadMarkReadSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        result = s.save()
        return Response(result, status=status.HTTP_200_OK)

    # ---------- Drafts ----------
    @action(detail=True, methods=["get"], url_path="draft")
    def get_draft(self, request, pk=None):
        thread = self.get_object()
        draft = DraftService.get(thread, request.user)
        if not draft:
            return Response({"id": None, "body": ""})
        return Response(DraftReadSerializer(draft).data)

    @action(detail=True, methods=["post"], url_path="draft")
    def save_draft(self, request, pk=None):
        thread = self.get_object()
        s = DraftWriteSerializer(data=request.data, context={"request": request, "thread": thread})
        s.is_valid(raise_exception=True)
        result = s.save()
        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=["delete"], url_path="draft")
    def clear_draft(self, request, pk=None):
        thread = self.get_object()
        DraftService.clear(thread, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ======================================================
# Message ViewSet
# ======================================================
class MessageViewSet(MessagePermissionMixin, viewsets.ModelViewSet):
    serializer_class = MessageReadSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        thread_id = self.request.query_params.get("thread")
        if not thread_id:
            thread_id = self.kwargs.get("thread_pk") or self.kwargs.get("thread_id")

        thread = get_object_or_404(Thread, pk=thread_id)
        since_id = self.request.query_params.get("since_id")
        with_deleted = self.request.query_params.get("with_deleted") in {"1", "true", "True", "yes"}
        qs = QueryService.messages_in_thread(user, thread, since_id=int(since_id) if since_id else None, with_deleted=with_deleted)
        return qs

    def get_serializer_class(self):
        if self.action in {"create"}:
            return MessageWriteSerializer
        if self.action in {"partial_update"}:
            return MessageWriteSerializer
        return MessageReadSerializer

    def perform_create(self, serializer):
        self.instance = serializer.save()

    def partial_update(self, request, *args, **kwargs):
        message: Message = self.get_object()
        new_body = (request.data.get("body") or "").strip()
        MessageService.edit(request.user, message, new_body)
        return Response(MessageReadSerializer(message).data)

    def destroy(self, request, *args, **kwargs):
        message: Message = self.get_object()
        MessageService.soft_delete(request.user, message)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ---------- Acciones ----------
    @action(detail=True, methods=["post"], url_path="restore")
    def restore(self, request, pk=None):
        message: Message = self.get_object()
        MessageService.restore(request.user, message)
        return Response(MessageReadSerializer(message).data)

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        message: Message = self.get_object()
        rows = MessageReceipt.objects.filter(message=message, user=request.user, status=ReceiptStatus.DELIVERED)\
                                     .update(status=ReceiptStatus.READ)
        return Response({"updated": rows})
