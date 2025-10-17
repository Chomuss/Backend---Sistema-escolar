from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission

# =========================================================
# Config & helpers de roles
# =========================================================

@dataclass(frozen=True)
class InventoryRolesConfig:
    staff_groups: tuple[str, ...] = ("inventario", "bodega", "ti")
    requester_groups: tuple[str, ...] = ("docentes", "profesores", "teachers")
    manager_perms: tuple[str, ...] = ("inventario.manage",)

def _cfg() -> InventoryRolesConfig:
    raw = getattr(settings, "INVENTORY_ROLES", None)
    if not raw:
        return InventoryRolesConfig()
    return InventoryRolesConfig(
        staff_groups=tuple(raw.get("staff_groups", ("inventario", "bodega", "ti"))),
        requester_groups=tuple(raw.get("requester_groups", ("docentes", "profesores", "teachers"))),
        manager_perms=tuple(raw.get("manager_perms", ("inventario.manage",))),
    )

def _user_groups_lower(user) -> set[str]:
    try:
        return {g.name.lower() for g in user.groups.all()}
    except Exception:
        return set()

def is_inventory_staff(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    groups = _user_groups_lower(user)
    cfg = _cfg()
    if any(g in groups for g in cfg.staff_groups):
        return True
    if any(user.has_perm(p) for p in cfg.manager_perms):
        return True
    return False

def is_inventory_requester(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    groups = _user_groups_lower(user)
    cfg = _cfg()
    return any(g in groups for g in cfg.requester_groups) or not is_inventory_staff(user)

def is_owner(obj, user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    for attr in ("requested_by", "created_by", "borrower", "reported_by", "owner"):
        u = getattr(obj, attr, None)
        if u and u == user:
            return True
    return False


# =========================================================
# Permisos base reutilizables
# =========================================================

class ReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS

class AuthenticatedReadOnlyOrStaffWrite(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return is_inventory_staff(request.user)


# =========================================================
# Permisos por recurso
# =========================================================

class AssetPermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"mark_maintenance", "retire", "move", "assign", "print_labels", "bulk_upload"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)


class ConsumablePermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"add_stock", "consume", "adjust", "bulk_upload"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class ReservationPermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"approve", "reject", "expire", "allocate"}
    OWNER_ALLOWED_ACTIONS = {"cancel"}

    def has_permission(self, request, view):
        action = getattr(view, "action", None)
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if action in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        if action in self.OWNER_ALLOWED_ACTIONS:
            return bool(request.user and request.user.is_authenticated)
        if view.action in {"create"}:
            return is_inventory_requester(request.user) or is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        action = getattr(view, "action", None)
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if is_inventory_staff(request.user):
            return True
        if action in self.OWNER_ALLOWED_ACTIONS:
            return is_owner(obj, request.user)
        if view.action in {"update", "partial_update"}:
            status_val = getattr(obj, "status", None)
            is_pending = str(status_val).upper() in {"PENDIENTE", "PENDING"} if status_val else True
            return is_owner(obj, request.user) and is_pending
        if view.action in {"destroy"}:
            return False
        return False


class LoanPermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"create", "deliver", "return_", "extend", "fine", "lost", "close"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        action = getattr(view, "action", None)
        if action in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated and (is_inventory_staff(request.user) or is_owner(obj, request.user)))
        return is_inventory_staff(request.user)


class MaintenancePermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"start", "hold", "close", "assign_technician", "add_cost"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        tech = getattr(obj, "assigned_to", None)
        if tech and request.user == tech:
            return True
        return is_inventory_staff(request.user)


class IncidentPermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"close", "grade_severity", "link_ticket"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        if view.action in {"create"}:
            return bool(request.user and request.user.is_authenticated)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if is_inventory_staff(request.user):
            return True
        if view.action in {"update", "partial_update"} and is_owner(obj, request.user):
            status_val = getattr(obj, "status", None)
            is_closed = str(status_val).upper() in {"CERRADO", "CLOSED"} if status_val else False
            return not is_closed
        return False


class AuditPermission(BasePermission):
    STAFF_ONLY_ACTIONS = {"create", "close", "load_entries", "reconcile"}

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if getattr(view, "action", None) in self.STAFF_ONLY_ACTIONS:
            return is_inventory_staff(request.user)
        return is_inventory_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return is_inventory_staff(request.user)
