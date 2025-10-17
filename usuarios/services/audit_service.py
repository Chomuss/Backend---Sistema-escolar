# apps/usuarios/services/audit_service.py
from __future__ import annotations

import logging
from typing import Any

from django.http import HttpRequest
from django.utils import timezone

from ..models import AuditLog, User

logger = logging.getLogger(__name__)

# ======================================================
# Funciones principales
# ======================================================

def log_action(
    user: User | None,
    action: str,
    request: HttpRequest | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """
    Registra un evento en la tabla de auditoría (AuditLog).

    Parámetros:
    - user: instancia de usuario o None (acciones del sistema)
    - action: tipo de acción ('CREATE', 'UPDATE', 'LOGIN', etc.)
    - request: opcional, para capturar IP y User-Agent
    - extra: dict opcional con información adicional
    """
    try:
        ip = None
        ua = ""
        if request:
            ip = _get_client_ip(request)
            ua = request.META.get("HTTP_USER_AGENT", "")[:255]

        AuditLog.objects.create(
            user=user,
            action=action,
            ip_address=ip,
            user_agent=ua,
            extra=extra or {},
            created_at=timezone.now(),
        )
        logger.info(f"[AUDIT] {user or 'SYSTEM'} → {action} ({ip})")

    except Exception as e:
        logger.error(f"[AUDIT] Error registrando acción '{action}': {e}")


def log_login(user: User, request: HttpRequest | None = None) -> None:
    """Registro rápido de inicio de sesión."""
    log_action(user=user, action="LOGIN", request=request)


def log_logout(user: User, request: HttpRequest | None = None) -> None:
    """Registro rápido de cierre de sesión."""
    log_action(user=user, action="LOGOUT", request=request)


def log_create(user: User, model_name: str, instance_id: Any, request: HttpRequest | None = None) -> None:
    """Registro rápido de creación de un objeto."""
    log_action(user=user, action="CREATE", request=request, extra={"model": model_name, "id": instance_id})


def log_update(user: User, model_name: str, instance_id: Any, request: HttpRequest | None = None) -> None:
    """Registro rápido de actualización."""
    log_action(user=user, action="UPDATE", request=request, extra={"model": model_name, "id": instance_id})


def log_delete(user: User, model_name: str, instance_id: Any, request: HttpRequest | None = None) -> None:
    """Registro rápido de eliminación."""
    log_action(user=user, action="DELETE", request=request, extra={"model": model_name, "id": instance_id})


# ======================================================
# Funciones auxiliares
# ======================================================

def _get_client_ip(request: HttpRequest) -> str | None:
    """Obtiene la IP del cliente desde request (maneja cabeceras proxy)."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
