# apps/usuarios/services/auth_service.py
from __future__ import annotations

import logging
from datetime import timedelta
from typing import TypeVar

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.models import AbstractBaseUser
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils import timezone

from .audit_service import log_action, log_login, log_logout

# ======================================================
# Usuario dinámico de Django (tipado limpio)
# ======================================================
User = get_user_model()
TUser = TypeVar("TUser", bound=AbstractBaseUser)

logger = logging.getLogger(__name__)


# ======================================================
# LOGIN / LOGOUT
# ======================================================
def login_user(request, username: str, password: str) -> tuple[bool, TUser | None, str]:
    """
    Intenta autenticar y registrar el inicio de sesión.
    Retorna (éxito, usuario, mensaje).
    """
    user = authenticate(request, username=username, password=password)
    if user is None:
        return False, None, "Credenciales inválidas."

    if not user.is_active:
        return False, None, "Cuenta deshabilitada."

    if getattr(user, "account_status", "ACT") != "ACT":
        display = getattr(user, "get_account_status_display", lambda: "Desconocido")
        return False, None, f"Cuenta no activa ({display()})."

    login(request, user)
    log_login(user, request)
    return True, user, "Inicio de sesión exitoso."


def logout_user(request) -> None:
    """Cierra la sesión actual y registra la acción."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        log_logout(user, request)
    logout(request)


# ======================================================
# VERIFICACIÓN DE CUENTA
# ======================================================
def verify_account(user: TUser, token: str) -> bool:
    """
    Verifica un usuario a partir de un token.
    Si el modelo no posee 'is_verified', simplemente valida el token.
    """
    if not default_token_generator.check_token(user, token):
        return False

    if hasattr(user, "is_verified"):
        user.is_verified = True
        user.save(update_fields=["is_verified"])
        log_action(user, "VERIFY")
    else:
        log_action(user, "VERIFY_OK")

    return True


def send_verification_email(user: TUser) -> str:
    """
    Envía un correo con enlace de verificación.
    Retorna el token generado (útil para pruebas).
    """
    token = default_token_generator.make_token(user)
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:5173")
    link = f"{frontend_url}/verify/{user.pk}/{token}"

    subject = "Verificación de cuenta"
    message = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Confirma tu cuenta ingresando al siguiente enlace:\n{link}\n\n"
        "Si no solicitaste esto, ignora este mensaje."
    )

    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email])
    log_action(user, "SEND_VERIFY_EMAIL", extra={"to": user.email})
    return token


# ======================================================
# BLOQUEO TEMPORAL POR INTENTOS FALLIDOS
# ======================================================
_FAILED_LOGINS: dict[str, list] = {}


def register_failed_login(username: str) -> None:
    """Registra intento fallido en memoria (temporal)."""
    now = timezone.now()
    key = username.lower()
    _FAILED_LOGINS.setdefault(key, []).append(now)
    # Limpieza de eventos antiguos (>10 min)
    _FAILED_LOGINS[key] = [t for t in _FAILED_LOGINS[key] if t > now - timedelta(minutes=10)]


def is_account_locked(username: str, max_attempts: int = 5, window_min: int = 10) -> bool:
    """Devuelve True si excede intentos fallidos recientes."""
    events = _FAILED_LOGINS.get(username.lower(), [])
    recent = [t for t in events if t > timezone.now() - timedelta(minutes=window_min)]
    return len(recent) >= max_attempts


# ======================================================
# RECUPERACIÓN DE CONTRASEÑA
# ======================================================
def send_password_reset_email(user: TUser) -> str:
    """
    Envía correo con enlace de restablecimiento de contraseña.
    Retorna token generado.
    """
    token = default_token_generator.make_token(user)
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:5173")
    link = f"{frontend_url}/reset-password/{user.pk}/{token}"

    subject = "Restablecimiento de contraseña"
    message = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Puedes restablecer tu contraseña en el siguiente enlace:\n{link}\n\n"
        "Si no solicitaste esto, ignora este mensaje."
    )

    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email])
    log_action(user, "SEND_RESET_EMAIL", extra={"to": user.email})
    return token


def reset_password(user: TUser, token: str, new_password: str) -> bool:
    """
    Cambia la contraseña si el token es válido.
    """
    if not default_token_generator.check_token(user, token):
        return False

    user.set_password(new_password)

    if hasattr(user, "must_change_password"):
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
    else:
        user.save(update_fields=["password"])

    log_action(user, "RESET_PASS")
    return True
