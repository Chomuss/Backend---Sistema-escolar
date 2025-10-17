# mensajeria/permissions.py
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib.auth import get_user_model
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .choices import MessageVisibility, ParticipantRole
from .models import Message, Thread, ThreadParticipant
from .validators import validate_can_message

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# ============== Helpers ==============
def _get_thread_from_request(view, obj: Any = None) -> Thread | None:
    """
    Intenta resolver el Thread a partir del objeto o de los kwargs/params de la vista.
    """
    if isinstance(obj, Thread):
        return obj

    if isinstance(obj, Message):
        return obj.thread

    tid = None
    # 1) kwargs (rutas anidadas o detail)
    if hasattr(view, "kwargs"):
        tid = view.kwargs.get("thread_pk") or view.kwargs.get("thread_id") or None
        # Si estamos en el ViewSet de Thread, usar pk del detail
        if tid is None and getattr(view, "basename", "") in {"mensajeria-threads", "threads"}:
            tid = view.kwargs.get("pk")

    # 2) query param ?thread=
    if tid is None and hasattr(view, "request"):
        tid = view.request.query_params.get("thread")

    if tid:
        try:
            return Thread.objects.get(pk=int(tid))
        except Exception:
            return None
    return None


def _is_participant(user: User, thread: Thread) -> bool:
    return ThreadParticipant.objects.filter(thread=thread, user=user).exists()


def _is_manager(user: User, thread: Thread) -> bool:
    return (
        ThreadParticipant.objects.filter(
            thread=thread, user=user, role__in=[ParticipantRole.ADMIN, ParticipantRole.OWNER]
        ).exists()
        or thread.created_by_id == getattr(user, "id", None)
    )


# ============== Permisos (tuyos, corregidos) ==============
class IsAuthenticated(BasePermission):
    """Versión simple: requiere usuario autenticado."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


class IsThreadParticipant(BasePermission):
    """Debe pertenecer al hilo para acceder (salvo listar/crear hilos)."""
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        thread = _get_thread_from_request(view)
        # Si es el ViewSet de hilos:
        if thread is None and getattr(view, "basename", "") in {"mensajeria-threads", "threads"}:
            # listar/crear hilos: basta con estar autenticado
            return True
        return thread is not None and _is_participant(request.user, thread)

    def has_object_permission(self, request, view, obj):
        if not (request.user and request.user.is_authenticated):
            return False
        thread = _get_thread_from_request(view, obj=obj)
        return thread is not None and _is_participant(request.user, thread)


class CanManageThread(BasePermission):
    """Gestionar hilo: admin/owner o creador del hilo."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        thread = _get_thread_from_request(view)
        return thread is not None and _is_manager(request.user, thread)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        thread = _get_thread_from_request(view, obj=obj)
        return thread is not None and _is_manager(request.user, thread)


class CanSendMessage(BasePermission):
    """
    Enviar/crear mensajes:
      - Debe pertenecer al hilo
      - Debe pasar validate_can_message (bloqueos/difusión)
    Editar/borrar:
      - Autor o manager
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        # Crear mensaje
        if getattr(view, "basename", "") in {"mensajeria-messages", "messages"} and request.method == "POST":
            thread = _get_thread_from_request(view)
            if thread is None:
                return False
            # Debe pertenecer
            if not _is_participant(request.user, thread):
                return False
            # Reglas de negocio (bloqueos, broadcast)
            try:
                validate_can_message(request.user, thread)
                return True
            except Exception:
                return False

        return True  # otras operaciones se validan a nivel de objeto

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True

        if isinstance(obj, Message):
            # Si fue soft-deleted/oculto, limitar acciones
            if obj.visibility != MessageVisibility.ACTIVE and request.method not in {"POST"}:
                return False
            # Autor siempre puede editar/borrar su mensaje
            if obj.sender_id == getattr(request.user, "id", None):
                return True
            # Manager del hilo también
            return _is_manager(request.user, obj.thread)

        if isinstance(obj, Thread):
            # Para crear en un hilo concreto, debe pertenecer
            return _is_participant(request.user, obj)

        return False


class MessageObjectPermission(BasePermission):
    """Permiso directo para acciones sobre un Message."""
    def has_object_permission(self, request, view, obj):
        if not isinstance(obj, Message):
            return True
        if request.method in SAFE_METHODS:
            return True
        if obj.sender_id == getattr(request.user, "id", None):
            return True
        return _is_manager(request.user, obj.thread)


# ============== Mixins (nuevos) ==============
class ThreadPermissionMixin:
    """
    Para ViewSets de Thread:
      - Lista/detalle: autenticado y participante (detail)
      - Crear: autenticado
      - Gestión (renombrar, roles, participantes, archivar): CanManageThread
    """
    permission_classes = [IsAuthenticated, IsThreadParticipant]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        try:
            # Sólo hilos donde participa
            return qs.filter(participants__user=user).distinct()
        except Exception:
            return qs.none()

    def get_permissions(self):
        action = getattr(self, "action", None)
        manage_actions = {
            "rename", "add_participants", "remove_participants",
            "change_role", "archive", "unarchive",
        }
        # Crear hilo: basta con autenticado
        if action in {"create"}:
            return [IsAuthenticated()]
        # Acciones de gestión: requiere manager
        if action in manage_actions:
            return [IsAuthenticated(), CanManageThread()]
        # Lectura y edición normal: participante
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsThreadParticipant()]


class MessagePermissionMixin:
    """
    Para ViewSets de Message:
      - Listar: participante del hilo
      - Crear: participante + reglas de envío (CanSendMessage)
      - Editar/Eliminar: autor o manager (MessageObjectPermission)
    """
    permission_classes = [IsAuthenticated, IsThreadParticipant]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        try:
            return qs.filter(thread__participants__user=user).distinct()
        except Exception:
            return qs.none()

    def get_permissions(self):
        action = getattr(self, "action", None)

        # Lectura
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]

        # Crear mensaje (enviar)
        if action in {"create"}:
            # participante + validaciones de envío
            return [IsAuthenticated(), IsThreadParticipant(), CanSendMessage()]

        # Update/Destroy sobre Message concreto
        if action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), MessageObjectPermission()]

        # Fallback para otras acciones de escritura (reacciones, flags, etc.)
        return [IsAuthenticated(), IsThreadParticipant()]


__all__ = [
    "IsAuthenticated",
    "IsThreadParticipant",
    "CanManageThread",
    "CanSendMessage",
    "MessageObjectPermission",
    "ThreadPermissionMixin",
    "MessagePermissionMixin",
]
