# apps/usuarios/signals.py
from __future__ import annotations

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import AuditLog, Profile, User
from .services.acl import sync_flag_groups
from .services.contacts import format_rut, normalize_email, normalize_phone


# ======================================================
# UTILIDADES
# ======================================================
def _ensure_username(instance: User) -> None:
    """Garantiza que todo usuario tenga username único y normalizado."""
    base = (instance.username or "").strip()
    if not base:
        mail = normalize_email(instance.email)
        base = (mail.split("@")[0] if mail else "user").strip() or "user"

    candidate = base
    i = 0
    while User.objects.exclude(pk=instance.pk).filter(username__iexact=candidate).exists():
        i += 1
        candidate = f"{base}{i}"
    instance.username = candidate


def _safe_log_action(user: User, action: str, **extra) -> None:
    """
    Registra una acción en AuditLog sin interrumpir ejecución.
    Si el servicio de auditoría no existe, ignora silenciosamente.
    """
    try:
        AuditLog.objects.create(user=user, action=action, extra=extra)
    except Exception:
        # fallback a servicio externo (opcional)
        try:
            from .services.audit_service import log_action
            log_action(user=user, action=action, extra=extra)
        except Exception:
            pass


# ======================================================
# SEÑALES PRINCIPALES
# ======================================================
@receiver(pre_save, sender=User)
def user_pre_save_normalize(sender, instance: User, **kwargs):
    """
    Limpieza y normalización de campos críticos antes de guardar:
    - email, teléfonos, rut, username
    """
    instance.email = normalize_email(instance.email)
    _ensure_username(instance)
    instance.phone = normalize_phone(instance.phone)
    instance.alt_phone = normalize_phone(instance.alt_phone)
    instance.rut = format_rut(instance.rut)


@receiver(post_save, sender=User)
def user_post_save_actions(sender, instance: User, created: bool, **kwargs):
    """
    Acciones automáticas tras guardar un usuario:
    - Sincroniza grupos rápidos según flags (docente, apoderado, staff).
    - Crea perfil si no existe.
    - Registra evento en auditoría.
    """
    # Sincronización de grupos (roles funcionales)
    try:
        sync_flag_groups(instance)
    except Exception:
        pass

    # Creación automática del perfil asociado
    try:
        Profile.objects.get_or_create(user=instance)
    except Exception:
        pass

    # Registro de auditoría
    if created:
        _safe_log_action(instance, "CREATE", username=instance.username, email=instance.email)
    else:
        _safe_log_action(instance, "UPDATE", username=instance.username)
