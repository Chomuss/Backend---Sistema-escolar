# apps/usuarios/services/acl.py
from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from django.contrib.auth.models import Group


def groups_config() -> dict:
    """
    Devuelve el mapeo configurable de grupos. Puedes sobreescribirlo en settings.USUARIOS_GROUPS.
    """
    return getattr(settings, "USUARIOS_GROUPS", {
        "docentes":   ("docentes",),
        "utp":        ("utp",),
        "direccion":  ("direccion",),
        "convivencia":("convivencia", "inspector"),
        "orientacion":("orientacion", "psicosocial"),
        "bodega":     ("bodega", "inventario", "ti"),
        "apoderados": ("apoderados",),
        # puedes agregar más claves personalizadas aquí si lo necesitas
    })

def _flag_groups_config() -> dict[str, str]:
    """
    Mapeo de flags rápidos -> nombre de grupo.
    Sobrescribible en settings.USUARIOS_FLAG_GROUPS
    """
    return getattr(settings, "USUARIOS_FLAG_GROUPS", {
        "is_teacher": "docentes",
        "is_guardian": "apoderados",
        "is_staff_aux": "personal",  # crea este grupo si no existe
    })

def ensure_groups_exist(group_names: Iterable[str]) -> list[Group]:
    names = {n.strip() for n in (group_names or []) if n and str(n).strip()}
    out: list[Group] = []
    for name in names:
        grp, _ = Group.objects.get_or_create(name=name)
        out.append(grp)
    return out

def add_to_groups(user, group_names: Iterable[str]) -> None:
    groups = ensure_groups_exist(group_names)
    for g in groups:
        user.groups.add(g)

def remove_from_groups(user, group_names: Iterable[str]) -> None:
    names = [n.strip() for n in (group_names or []) if n and str(n).strip()]
    if not names:
        return
    qs = Group.objects.filter(name__in=names)
    user.groups.remove(*list(qs))

def set_groups_by_names(user, group_names: Iterable[str]) -> None:
    """
    Reemplaza los grupos actuales del usuario por la lista dada.
    """
    groups = ensure_groups_exist(group_names)
    user.groups.set(groups)

def sync_flag_groups(user) -> None:
    """
    Sincroniza pertenencia a grupos según flags rápidos.
    - Crea los grupos si no existen.
    - Agrega/quita según flags is_teacher, is_guardian, is_staff_aux.
    """
    cfg = _flag_groups_config()
    desired: set[str] = set()
    if getattr(user, "is_teacher", False):
        desired.add(cfg["is_teacher"])
    if getattr(user, "is_guardian", False):
        desired.add(cfg["is_guardian"])
    if getattr(user, "is_staff_aux", False):
        desired.add(cfg["is_staff_aux"])

    # Asegura que existan
    ensure_groups_exist(desired)

    # Calcula diferencias
    current = set(user.groups.values_list("name", flat=True))
    to_add = desired - current
    to_remove = current - desired if any(k in current for k in cfg.values()) else set()

    if to_add:
        add_to_groups(user, to_add)
    if to_remove:
        remove_from_groups(user, to_remove)
