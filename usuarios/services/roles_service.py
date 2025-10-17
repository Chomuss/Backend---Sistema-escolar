from __future__ import annotations

from collections.abc import Iterable

from django.contrib.auth.models import Group, Permission
from django.db.models import Q


def list_groups() -> list[Group]:
    """Devuelve todos los grupos existentes ordenados alfabéticamente."""
    return list(Group.objects.all().order_by("name"))


def list_permissions() -> list[Permission]:
    """Devuelve todos los permisos globales disponibles."""
    return list(Permission.objects.select_related("content_type").order_by("content_type__app_label", "codename"))


def create_group(name: str, perms: Iterable[str] = ()) -> Group:
    """
    Crea un grupo (si no existe) y opcionalmente asigna permisos por codename.
    """
    grp, created = Group.objects.get_or_create(name=name)
    if perms:
        assign_permissions(grp, perms)
    return grp


def assign_permissions(group: Group, perm_codenames: Iterable[str]) -> None:
    """
    Asigna una lista de permisos (por codename) a un grupo.
    """
    perms = Permission.objects.filter(codename__in=list(perm_codenames))
    group.permissions.set(perms)


def get_group_permissions(group: Group) -> list[str]:
    """
    Devuelve los codenames de los permisos asignados a un grupo.
    """
    return list(group.permissions.values_list("codename", flat=True))


def search_permissions(term: str) -> list[dict[str, str]]:
    """
    Búsqueda de permisos por texto parcial (en codename o nombre legible).
    """
    qs = Permission.objects.filter(
        Q(codename__icontains=term) | Q(name__icontains=term)
    ).select_related("content_type")
    return [
        {
            "id": p.id,
            "codename": p.codename,
            "name": p.name,
            "app_label": p.content_type.app_label,
            "model": p.content_type.model,
        }
        for p in qs
    ]
