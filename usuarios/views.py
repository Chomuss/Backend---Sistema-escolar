from __future__ import annotations

from typing import Any

from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .choices import AccountStatus
from .filters import UserFilter
from .models import User
from .permissions import (
    IsAdminOrSelf,
    IsAuthenticatedAndActive,
    IsStaffOrReadOnly,
)
from .serializers import (
    PasswordChangeSerializer,
    PublicUserSerializer,
    SelfUpdateSerializer,
    UserListSerializer,
    UserReadSerializer,
    UserWriteSerializer,
)
from .services.acl import ensure_groups_exist, set_groups_by_names
from .services.audit_service import log_action
from .services.auth_service import send_password_reset_email
from .services.profile import update_roles_and_groups
from .validators import validate_avatar_file


# =========================
# Helpers
# =========================
def _abs_url(request, path: str | None) -> str | None:
    """Construye URL absoluta segura."""
    if not path:
        return None
    try:
        return request.build_absolute_uri(path)
    except Exception:
        return path


def ok_response(data: Any = None, **extra) -> Response:
    payload = {"ok": True}
    if data is not None:
        payload["data"] = data
    payload.update(extra)
    return Response(payload, status=status.HTTP_200_OK)


def error_response(detail: str, code: int = 400) -> Response:
    return Response({"ok": False, "detail": detail}, status=code)


# =========================
# Admin / Gestión de usuarios
# =========================
class UserViewSet(viewsets.ModelViewSet):
    """
    CRUD completo de usuarios institucionales.
    Incluye operaciones de roles, grupos, estado y avatar.
    """
    queryset = (
        User.objects.all()
        .select_related("profile")
        .prefetch_related("groups")
        .order_by("username")
    )
    filterset_class = UserFilter
    search_fields = ("username", "email", "first_name", "last_name", "rut", "phone", "alt_phone")
    ordering_fields = ("username", "email", "date_joined", "last_login")
    lookup_field = "pk"

    # ------------------------
    # Permisos dinámicos
    # ------------------------
    def get_permissions(self):
        staff_actions = {
            "create", "destroy",
            "set_roles", "set_groups",
            "avatar", "remove_avatar",
            "status", "deactivate", "reactivate",
            "bulk_status", "bulk_groups_add", "bulk_groups_remove",
            "reset_password_admin",
        }
        if self.action == "list":
            return [IsAuthenticated()]
        if self.action in staff_actions:
            return [IsAuthenticatedAndActive(), IsStaffOrReadOnly()]
        if self.action in {"retrieve", "update", "partial_update"}:
            return [IsAuthenticatedAndActive(), IsAdminOrSelf()]
        return [IsAuthenticatedAndActive()]

    def get_serializer_class(self):
        if self.action == "list":
            return UserListSerializer
        if self.action in {"create", "update", "partial_update"}:
            return UserWriteSerializer
        return UserReadSerializer

    # ------------------------
    # Acciones utilitarias
    # ------------------------
    @action(detail=False, methods=["get"], url_path="suggest")
    def suggest(self, request, *args, **kwargs):
        """Sugerencias de usuario para autocompletado."""
        q = (request.query_params.get("q") or "").strip()
        limit = int(request.query_params.get("limit") or 10)
        qs = self.filter_queryset(self.get_queryset())
        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        qs = qs[: max(1, min(limit, 50))]
        data = [
            {
                "id": u.id,
                "label": u.get_full_name() or u.username,
                "username": u.username,
                "avatar_url": _abs_url(request, u.avatar.url) if u.avatar else None,
            }
            for u in qs
        ]
        return ok_response(data=data)

    # ------------------------
    # Roles y grupos
    # ------------------------
    @action(detail=True, methods=["post"], url_path="set-roles")
    @transaction.atomic
    def set_roles(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        payload = request.data or {}
        obj = update_roles_and_groups(
            user,
            is_teacher=payload.get("is_teacher"),
            is_guardian=payload.get("is_guardian"),
            is_staff_aux=payload.get("is_staff_aux"),
            staff_area=payload.get("staff_area"),
            group_names=None,
        )
        log_action(request.user, "UPDATE_ROLES", request=request, extra={"target": user.id})
        return ok_response(UserReadSerializer(obj, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="set-groups")
    @transaction.atomic
    def set_groups(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        names = request.data.get("group_names") or []
        if not isinstance(names, list):
            return error_response(_("'group_names' debe ser una lista."))
        ensure_groups_exist(names)
        set_groups_by_names(user, names)
        log_action(request.user, "UPDATE_GROUPS", request=request, extra={"target": user.id})
        return ok_response(groups=list(user.groups.values_list("name", flat=True)))

    # ------------------------
    # Avatares
    # ------------------------
    @action(detail=True, methods=["post"], url_path="avatar")
    @transaction.atomic
    def avatar(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        file = request.FILES.get("avatar")
        if not file:
            return error_response(_("Falta archivo 'avatar'."))
        validate_avatar_file(file)
        user.avatar = file
        user.save(update_fields=["avatar"])
        log_action(request.user, "UPDATE_AVATAR", request=request, extra={"target": user.id})
        return ok_response(avatar_url=_abs_url(request, user.avatar.url))

    @action(detail=True, methods=["post"], url_path="avatar/remove")
    @transaction.atomic
    def remove_avatar(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        if user.avatar:
            user.avatar.delete(save=False)
            user.avatar = None
            user.save(update_fields=["avatar"])
            log_action(request.user, "REMOVE_AVATAR", request=request, extra={"target": user.id})
        return ok_response()

    # ------------------------
    # Estado de cuenta
    # ------------------------
    @action(detail=True, methods=["post"], url_path="status")
    @transaction.atomic
    def status(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        account_status = request.data.get("account_status")
        is_active = request.data.get("is_active")
        changed = False

        if account_status in dict(AccountStatus.choices):
            user.account_status = account_status
            changed = True
        if isinstance(is_active, bool):
            user.is_active = is_active
            changed = True

        if not changed:
            return error_response(_("Nada que actualizar."))

        user.save()
        log_action(request.user, "UPDATE_STATUS", request=request, extra={"target": user.id})
        return ok_response(UserReadSerializer(user, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="deactivate")
    @transaction.atomic
    def deactivate(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        if user == request.user and not request.user.is_superuser:
            return error_response(_("No puede desactivar su propia cuenta."), 403)
        user.is_active = False
        if user.account_status == AccountStatus.ACTIVE:
            user.account_status = AccountStatus.DEACTIVATED
        user.save()
        log_action(request.user, "DEACTIVATE", request=request, extra={"target": user.id})
        return ok_response(is_active=user.is_active, account_status=user.account_status)

    @action(detail=True, methods=["post"], url_path="reactivate")
    @transaction.atomic
    def reactivate(self, request, pk=None):
        user = self.get_queryset().select_for_update().get(pk=pk)
        if user.account_status == AccountStatus.LOCKED:
            return error_response(_("No se puede reactivar una cuenta bloqueada manualmente."), 403)
        user.is_active = True
        if user.account_status in (
            AccountStatus.DEACTIVATED,
            AccountStatus.SUSPENDED,
            AccountStatus.LOCKED,
        ):
            user.account_status = AccountStatus.ACTIVE
        user.save()
        log_action(request.user, "REACTIVATE", request=request, extra={"target": user.id})
        return ok_response(is_active=user.is_active, account_status=user.account_status)

    # ------------------------
    # Reinicio de contraseña (admin)
    # ------------------------
    @action(detail=True, methods=["post"], url_path="reset-password-admin")
    @transaction.atomic
    def reset_password_admin(self, request, pk=None):
        """Permite a un administrador generar correo de restablecimiento."""
        user = self.get_object()
        if not user.email:
            return error_response(_("El usuario no tiene correo registrado."))
        token = send_password_reset_email(user)
        log_action(request.user, "RESET_PASS_ADMIN", request=request, extra={"target": user.id})
        return ok_response(message="Correo de restablecimiento enviado.", token_preview=token[:8] + "…")

    # ------------------------
    # Operaciones masivas
    # ------------------------
    @action(detail=False, methods=["post"], url_path="bulk/status")
    @transaction.atomic
    def bulk_status(self, request, *args, **kwargs):
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return error_response(_("'ids' debe ser lista no vacía."))
        qs = self.get_queryset().filter(id__in=ids)
        if not qs.exists():
            return error_response(_("Usuarios no encontrados."))
        payload = {}
        if request.data.get("account_status") in dict(AccountStatus.choices):
            payload["account_status"] = request.data["account_status"]
        if isinstance(request.data.get("is_active"), bool):
            payload["is_active"] = request.data["is_active"]
        if not payload:
            return error_response(_("Nada que actualizar."))
        updated = qs.update(**payload)
        log_action(request.user, "BULK_STATUS", request=request, extra={"count": updated})
        return ok_response(updated=updated)

    @action(detail=False, methods=["post"], url_path="bulk/groups/add")
    @transaction.atomic
    def bulk_groups_add(self, request, *args, **kwargs):
        ids = request.data.get("ids") or []
        names = request.data.get("group_names") or []
        if not isinstance(ids, list) or not ids:
            return error_response(_("'ids' debe ser lista no vacía."))
        if not isinstance(names, list) or not names:
            return error_response(_("'group_names' debe ser lista no vacía."))
        ensure_groups_exist(names)
        users = list(self.get_queryset().filter(id__in=ids))
        for u in users:
            set_groups_by_names(
                u,
                sorted(set(list(u.groups.values_list("name", flat=True)) + names)),
            )
        log_action(request.user, "BULK_GROUPS_ADD", request=request, extra={"count": len(users)})
        return ok_response(count=len(users))

    @action(detail=False, methods=["post"], url_path="bulk/groups/remove")
    @transaction.atomic
    def bulk_groups_remove(self, request, *args, **kwargs):
        ids = request.data.get("ids") or []
        names = request.data.get("group_names") or []
        if not isinstance(ids, list) or not ids:
            return error_response(_("'ids' debe ser lista no vacía."))
        if not isinstance(names, list) or not names:
            return error_response(_("'group_names' debe ser lista no vacía."))
        users = list(self.get_queryset().filter(id__in=ids).prefetch_related("groups"))
        names_set = set(names)
        for u in users:
            current = set(u.groups.values_list("name", flat=True))
            new_list = sorted(current - names_set)
            set_groups_by_names(u, new_list)
        log_action(request.user, "BULK_GROUPS_REMOVE", request=request, extra={"count": len(users)})
        return ok_response(count=len(users))


# =========================
# Perfil propio (me/)
# =========================
class MeView(APIView):
    permission_classes = [IsAuthenticatedAndActive]

    def get(self, request, *args, **kwargs):
        return ok_response(UserReadSerializer(request.user, context={"request": request}).data)

    def put(self, request, *args, **kwargs):
        return self._update(request, partial=False)

    def patch(self, request, *args, **kwargs):
        return self._update(request, partial=True)

    @transaction.atomic
    def _update(self, request, *, partial: bool):
        s = SelfUpdateSerializer(instance=request.user, data=request.data, partial=partial, context={"request": request})
        avatar = request.FILES.get("avatar")
        if avatar:
            validate_avatar_file(avatar)
        s.is_valid(raise_exception=True)
        user = s.save()
        log_action(request.user, "SELF_UPDATE", request=request)
        return ok_response(UserReadSerializer(user, context={"request": request}).data)


# =========================
# Cambio de contraseña
# =========================
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticatedAndActive]

    def post(self, request, *args, **kwargs):
        s = PasswordChangeSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        s.save()
        update_session_auth_hash(request, request.user)
        log_action(request.user, "CHANGE_PASSWORD", request=request)
        return ok_response()


# =========================
# Perfil público
# =========================
class PublicUserViewSet(mixins.RetrieveModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = User.objects.filter(is_active=True).select_related("profile")
    serializer_class = PublicUserSerializer
    permission_classes = []  # lectura pública
    search_fields = ("username", "first_name", "last_name")
    ordering_fields = ("username", "first_name", "last_name")
