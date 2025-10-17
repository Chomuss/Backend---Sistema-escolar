from __future__ import annotations

from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .choices import VisibilityScope

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore

    from .models import Observation
else:
    User = get_user_model()


OBS_SCOPE_GROUPS = getattr(settings, "OBS_SCOPE_GROUPS", {
    "curso": ("docentes",),
    "convivencia": ("convivencia",),
    "orientacion": ("orientacion",),
    "direccion": ("direccion", "utp"),
})

def _user_in_any_group(user: User, groups: tuple[str, ...]) -> bool:
    if not groups:
        return False
    user_groups = set(user.groups.values_list("name", flat=True))
    return any(g in user_groups for g in groups)

def _has_scope_course_team(user: User, obs: Observation) -> bool:
    if user.is_staff or obs.author_id == user.id or (obs.coauthor_id and obs.coauthor_id == user.id):
        return True
    return _user_in_any_group(user, OBS_SCOPE_GROUPS.get("curso", ()))

def _has_scope_convivencia(user: User, obs: Observation) -> bool:
    return user.is_staff or _user_in_any_group(user, OBS_SCOPE_GROUPS.get("convivencia", ()))

def _has_scope_orientacion(user: User, obs: Observation) -> bool:
    return user.is_staff or _user_in_any_group(user, OBS_SCOPE_GROUPS.get("orientacion", ()))

def _has_scope_direccion(user: User, obs: Observation) -> bool:
    return user.is_staff or _user_in_any_group(user, OBS_SCOPE_GROUPS.get("direccion", ()))

def _can_view_by_scope(user: User, obs: Observation) -> bool:
    scope = obs.visibility_scope
    if scope == VisibilityScope.SOLO_AUTOR:
        return user.is_staff or obs.author_id == user.id or (obs.coauthor_id and obs.coauthor_id == user.id)
    if scope == VisibilityScope.EQUIPO_CURSO:
        return _has_scope_course_team(user, obs)
    if scope == VisibilityScope.CONVIVENCIA_ESCOLAR:
        return _has_scope_convivencia(user, obs) or _has_scope_course_team(user, obs) or _has_scope_direccion(user, obs)
    if scope == VisibilityScope.ORIENTACION_PSICOSOCIAL:
        return _has_scope_orientacion(user, obs) or _has_scope_direccion(user, obs)
    if scope == VisibilityScope.DIRECCION_UTP:
        return _has_scope_direccion(user, obs)
    if scope == VisibilityScope.APODERADOS_CON_CONSENT:
        return _has_scope_course_team(user, obs) or _has_scope_direccion(user, obs)
    return False


# =========================================================
# Permisos DRF
# =========================================================
class IsAuthenticated(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


class CanViewObservation(BasePermission):
    def has_object_permission(self, request, view, obj: Observation):
        return _can_view_by_scope(request.user, obj)


class CanEditObservation(BasePermission):
    def has_object_permission(self, request, view, obj: Observation):
        if request.method in SAFE_METHODS:
            return True
        if request.user.is_staff or obj.author_id == request.user.id or (obj.coauthor_id and obj.coauthor_id == request.user.id):
            return True
        if _has_scope_course_team(request.user, obj):
            return True
        if obj.visibility_scope == VisibilityScope.DIRECCION_UTP and _has_scope_direccion(request.user, obj):
            return True
        return False


class CanShareWithGuardians(BasePermission):
    def has_object_permission(self, request, view, obj: Observation):
        return (
            _has_scope_course_team(request.user, obj)
            or _has_scope_direccion(request.user, obj)
            or _has_scope_orientacion(request.user, obj)
            or request.user.is_staff
        )
