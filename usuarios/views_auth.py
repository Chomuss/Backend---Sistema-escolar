# apps/usuarios/views_auth.py
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .serializers import UserReadSerializer
from .serializers_auth import (
    EmailActionSerializer,
    LoginSerializer,
    PasswordResetSerializer,
    VerifyAccountSerializer,
)
from .services.audit_service import log_action
from .services.auth_service import (
    is_account_locked,
    login_user,
    logout_user,
    register_failed_login,
    reset_password,
    send_password_reset_email,
    send_verification_email,
    verify_account,
)

User = get_user_model()


# =========================
# Helpers
# =========================
def ok_response(data: dict | None = None, **extra) -> Response:
    payload = {"ok": True}
    if data:
        payload["data"] = data
    payload.update(extra)
    return Response(payload, status=status.HTTP_200_OK)


def error_response(detail: str, code: int = 400) -> Response:
    return Response({"ok": False, "detail": detail}, status=code)


# =========================
# Auth API
# =========================
class AuthViewSet(viewsets.ViewSet):
    """
    Endpoints de autenticación extendida:
      - /api/usuarios/auth/login/
      - /api/usuarios/auth/logout/
      - /api/usuarios/auth/verify/
      - /api/usuarios/auth/send-verification/
      - /api/usuarios/auth/send-reset/
      - /api/usuarios/auth/reset/
    """

    # ======================================================
    # LOGIN
    # ======================================================
    @action(detail=False, methods=["post"], permission_classes=[AllowAny])
    def login(self, request):
        """Autentica al usuario y retorna sus datos."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        username = data["username"]
        password = data["password"]

        # protección por intentos fallidos
        if is_account_locked(username):
            log_action(None, "LOGIN_LOCKED", request=request, extra={"username": username})
            return error_response(_("Cuenta bloqueada temporalmente por intentos fallidos."), 403)

        ok, user, msg = login_user(request, username, password)
        if not ok:
            register_failed_login(username)
            log_action(None, "LOGIN_FAILED", request=request, extra={"username": username})
            return error_response(msg)

        log_action(user, "LOGIN", request=request)
        return ok_response(
            data={"user": UserReadSerializer(user, context={"request": request}).data},
            detail=msg,
        )

    # ======================================================
    # LOGOUT
    # ======================================================
    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated])
    def logout(self, request):
        """Cierra sesión del usuario autenticado."""
        logout_user(request)
        log_action(request.user, "LOGOUT", request=request)
        return ok_response(detail=_("Sesión cerrada correctamente."))

    # ======================================================
    # VERIFICACIÓN DE CUENTA
    # ======================================================
    @action(detail=False, methods=["post"], permission_classes=[AllowAny])
    @transaction.atomic
    def verify(self, request):
        """Verifica una cuenta mediante user_id y token."""
        serializer = VerifyAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user_id = serializer.validated_data["user_id"]
        token = serializer.validated_data["token"]

        try:
            user = User.objects.select_for_update().get(pk=user_id)
        except User.DoesNotExist:
            return error_response(_("Usuario no encontrado."), 404)

        if verify_account(user, token):
            log_action(user, "VERIFY_ACCOUNT", request=request)
            return ok_response(detail=_("Cuenta verificada exitosamente."))
        log_action(user, "VERIFY_FAILED", request=request)
        return error_response(_("Token inválido o expirado."))

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated])
    def send_verification(self, request):
        """Reenvía el correo de verificación al usuario autenticado."""
        token = send_verification_email(request.user)
        log_action(request.user, "SEND_VERIFY_EMAIL", request=request)
        return ok_response(detail=_("Correo de verificación enviado."), token_preview=token[:8] + "…")

    # ======================================================
    # RECUPERACIÓN DE CONTRASEÑA
    # ======================================================
    @action(detail=False, methods=["post"], permission_classes=[AllowAny])
    def send_reset(self, request):
        """Envía un correo con enlace de restablecimiento de contraseña."""
        serializer = EmailActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            return error_response(_("No existe ningún usuario con ese correo."), 404)

        token = send_password_reset_email(user)
        log_action(user, "SEND_RESET_EMAIL", request=request)
        return ok_response(detail=_("Correo de restablecimiento enviado."), token_preview=token[:8] + "…")

    @action(detail=False, methods=["post"], permission_classes=[AllowAny])
    @transaction.atomic
    def reset(self, request):
        """Restablece la contraseña mediante token válido."""
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user_id = data["user_id"]
        token = data["token"]
        new_password = data["new_password"]

        try:
            user = User.objects.select_for_update().get(pk=user_id)
        except User.DoesNotExist:
            return error_response(_("Usuario no encontrado."), 404)

        if reset_password(user, token, new_password):
            log_action(user, "RESET_PASSWORD", request=request)
            return ok_response(detail=_("Contraseña restablecida exitosamente."))
        log_action(user, "RESET_PASSWORD_FAILED", request=request)
        return error_response(_("Token inválido o expirado."))
