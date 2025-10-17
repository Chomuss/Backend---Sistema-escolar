# apps/salas/permissions.py
from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Room, RoomClosure, RoomReservation


# =========================
# Helpers
# =========================
def _policies() -> dict:
    return {
        "MANAGER_GROUPS": ("utp", "direccion", "ti"),
        "RESERVER_GROUPS": ("docentes", "ti", "direccion"),
        **getattr(settings, "SALAS_POLICIES", {}),
    }

def _in_groups(user, names: Iterable[str]) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return user.groups.filter(name__in=list(names or ())).exists()

def _is_room_manager(user, room: Room) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    pol = _policies()
    if room.managers.filter(id=user.id).exists():
        return True
    if _in_groups(user, pol["MANAGER_GROUPS"]):
        return True
    return bool(getattr(user, "is_staff", False))

def _obj_room(obj) -> Room | None:
    if isinstance(obj, Room):
        return obj
    if isinstance(obj, RoomReservation):
        return obj.room
    if isinstance(obj, RoomClosure):
        return obj.room
    return None


# =========================
# Permisos
# =========================
class IsAuthenticatedAndActive(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active)


class CanReserveRooms(BasePermission):
    """
    Puede reservar (crear/solicitar) si está en grupos permitidos o es staff.
    Lectura siempre que esté autenticado.
    """
    def has_permission(self, request, view):
        u = request.user
        if request.method in SAFE_METHODS:
            return bool(u and u.is_authenticated)
        if not (u and u.is_authenticated):
            return False
        pol = _policies()
        return _in_groups(u, pol["RESERVER_GROUPS"]) or bool(u.is_staff)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class CanManageRooms(BasePermission):
    """
    Administra salas/reservas/cierres: managers de sala, grupos de manager o staff.
    """
    def has_permission(self, request, view):
        u = request.user
        if request.method in SAFE_METHODS:
            return bool(u and u.is_authenticated)
        return bool(u and u.is_authenticated and (u.is_staff or _in_groups(u, _policies()["MANAGER_GROUPS"])))

    def has_object_permission(self, request, view, obj):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        room = _obj_room(obj)
        if room and _is_room_manager(u, room):
            return True
        return bool(u.is_staff or _in_groups(u, _policies()["MANAGER_GROUPS"]))


class IsRoomManager(BasePermission):
    """
    Permiso de objeto: el usuario administra la sala relacionada.
    """
    def has_object_permission(self, request, view, obj):
        u = request.user
        room = _obj_room(obj)
        if not room:
            return False
        return _is_room_manager(u, room)
