from __future__ import annotations

from collections.abc import Iterable

from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import (
    Session,
    SupportPlan,
)
from .policies import get_policies


# =========================
# Helpers
# =========================
def _pol() -> dict:
    return {
        "PDA_MANAGER_GROUPS": ("pda", "utp", "direccion"),
        "PDA_TEACHER_GROUPS": ("docentes", "profesores"),
        "PDA_GUARDIAN_GROUPS": ("apoderados",),
        "ALLOW_GUARDIAN_READ": False,
        **get_policies(),
    }

def _in_groups(user, names: Iterable[str]) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return user.groups.filter(name__in=list(names or ())).exists()

def _is_manager(user) -> bool:
    pol = _pol()
    return bool(user and user.is_authenticated and (user.is_staff or _in_groups(user, pol["PDA_MANAGER_GROUPS"])))

def _is_teacher(user) -> bool:
    pol = _pol()
    return bool(user and user.is_authenticated and _in_groups(user, pol["PDA_TEACHER_GROUPS"]))


# =========================
# Permisos base
# =========================
class IsAuthenticatedAndActive(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active)


class CanManagePDA(BasePermission):
    """Permisos de escritura global: PDA/UTP/Dirección/Staff."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return IsAuthenticatedAndActive().has_permission(request, view)
        return _is_manager(request.user)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class CanEditPlan(BasePermission):
    """Editar plan: manager o propietario del plan."""
    def has_object_permission(self, request, view, obj: SupportPlan):
        u = request.user
        if request.method in SAFE_METHODS:
            return bool(u and u.is_authenticated)
        return _is_manager(u) or (obj.owner_id == getattr(u, "id", None))


class CanEditSession(BasePermission):
    """Editar sesión: manager o profesional asignado."""
    def has_object_permission(self, request, view, obj: Session):
        u = request.user
        if request.method in SAFE_METHODS:
            return bool(u and u.is_authenticated)
        return _is_manager(u) or (obj.professional_id == getattr(u, "id", None))
