# apps/usuarios/services/profile.py
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.contrib.auth import password_validation
from django.db import transaction

from ..models import User
from .acl import ensure_groups_exist, set_groups_by_names, sync_flag_groups
from .contacts import format_rut, normalize_email, normalize_phone

ALLOWED_SELF_FIELDS = {
    "first_name", "last_name", "phone", "alt_phone",
    "contact_pref", "language", "timezone", "bio", "avatar",
}

@transaction.atomic
def update_profile(user: User, data: dict[str, Any], *, self_update: bool = False) -> User:
    """
    Actualiza el perfil del usuario.
    - Si self_update=True, sólo permite campos en ALLOWED_SELF_FIELDS.
    - Normaliza email (si viene), teléfonos y RUT (si vienen).
    """
    allowed = ALLOWED_SELF_FIELDS if self_update else None
    mutable = dict(data)

    # Normalizaciones
    if "email" in mutable:
        mutable["email"] = normalize_email(mutable.get("email"))
    if "phone" in mutable:
        mutable["phone"] = normalize_phone(mutable.get("phone"))
    if "alt_phone" in mutable:
        mutable["alt_phone"] = normalize_phone(mutable.get("alt_phone"))
    if "rut" in mutable:
        mutable["rut"] = format_rut(mutable.get("rut"))

    for k, v in mutable.items():
        if allowed is not None and k not in allowed:
            continue
        setattr(user, k, v)
    user.save()
    return user

@transaction.atomic
def change_password(user: User, old_password: str, new_password: str) -> None:
    if not user.check_password(old_password):
        raise ValueError("La contraseña actual no es correcta.")
    password_validation.validate_password(new_password, user=user)
    user.set_password(new_password)
    user.save(update_fields=["password"])

@transaction.atomic
def update_roles_and_groups(
    user: User,
    *,
    is_teacher: bool | None = None,
    is_guardian: bool | None = None,
    is_staff_aux: bool | None = None,
    staff_area: str | None = None,
    group_names: Iterable[str] | None = None,
) -> User:
    """
    Ajusta flags rápidos y grupos explícitos (si se entregan).
    """
    changed = False
    if is_teacher is not None and user.is_teacher != bool(is_teacher):
        user.is_teacher = bool(is_teacher); changed = True
    if is_guardian is not None and user.is_guardian != bool(is_guardian):
        user.is_guardian = bool(is_guardian); changed = True
    if is_staff_aux is not None and user.is_staff_aux != bool(is_staff_aux):
        user.is_staff_aux = bool(is_staff_aux); changed = True
    if staff_area is not None and user.staff_area != staff_area:
        user.staff_area = staff_area; changed = True

    if changed:
        user.save()

    # Sincroniza grupos por flags
    sync_flag_groups(user)

    # Set explícito de grupos si se entrega
    if group_names is not None:
        ensure_groups_exist(group_names)
        set_groups_by_names(user, group_names)

    return user
