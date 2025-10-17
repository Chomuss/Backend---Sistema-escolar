# apps/usuarios/permissions.py
from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission


# =========================
# Helpers
# =========================
def user_in_any_group(user, group_names: Iterable[str]) -> bool:
    if not user or not user.is_authenticated:
        return False
    names = set(group_names or [])
    if not names:
        return False
    return user.groups.filter(name__in=list(names)).exists()

def user_has_any_perm(user, perm_codes: Iterable[str]) -> bool:
    return any(user.has_perm(code) for code in (perm_codes or []))


# =========================
# Mapeo de grupos configurable
# =========================
# Puedes personalizar estos grupos en settings.USUARIOS_GROUPS
USUARIOS_GROUPS = getattr(settings, "USUARIOS_GROUPS", {
    "docentes":   ("docentes",),
    "utp":        ("utp",),
    "direccion":  ("direccion",),
    "convivencia":("convivencia", "inspector"),
    "orientacion":("orientacion", "psicosocial"),
    "bodega":     ("bodega", "inventario", "ti"),
    "apoderados": ("apoderados",),
})


# =========================
# Permisos DRF
# =========================
class IsAuthenticatedAndActive(BasePermission):
    """Usuario autenticado y activo."""
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active)


class IsStaffOrReadOnly(BasePermission):
    """Solo staff puede escribir; lectura pública (o autenticada según vista)."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)


class IsSelf(BasePermission):
    """El usuario solo puede acceder a su propio objeto (obj.id == request.user.id)."""
    def has_object_permission(self, request, view, obj):
        return bool(request.user and request.user.is_authenticated and getattr(obj, "id", None) == request.user.id)


class IsAdminOrSelf(BasePermission):
    """
    Admin/staff siempre; si no, solo el propio usuario.
    - En métodos de lectura permite si está autenticado (el objeto se controla en has_object_permission).
    """
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated)

    def has_object_permission(self, request, view, obj):
        u = request.user
        if not u or not u.is_authenticated:
            return False
        if u.is_staff or u.is_superuser:
            return True
        return getattr(obj, "id", None) == u.id


class IsTeacher(BasePermission):
    """Docente por flag o pertenencia a grupo 'docentes'."""
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if getattr(u, "is_teacher", False):
            return True
        return user_in_any_group(u, USUARIOS_GROUPS.get("docentes", ()))


class IsGuardian(BasePermission):
    """Apoderado por flag o grupo 'apoderados'."""
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if getattr(u, "is_guardian", False):
            return True
        return user_in_any_group(u, USUARIOS_GROUPS.get("apoderados", ()))


class IsDirectorOrUtp(BasePermission):
    """Dirección o UTP (grupos 'direccion' o 'utp')."""
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        return user_in_any_group(u, USUARIOS_GROUPS.get("direccion", ())) or \
               user_in_any_group(u, USUARIOS_GROUPS.get("utp", ()))


class InRequiredGroups(BasePermission):
    """
    Permiso genérico parametrizable desde la vista:
    - En la ViewSet define: required_groups = ("docentes", "direccion")
    Se aceptan claves del diccionario USUARIOS_GROUPS o nombres de grupos directos.
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        required = getattr(view, "required_groups", ()) or ()
        expanded: set[str] = set()
        for key in required:
            # si es clave conocida, expande; si no, trátalo como nombre de grupo
            expanded.update(USUARIOS_GROUPS.get(key, (key,)))
        return user_in_any_group(u, expanded)


class HasAnyDjangoPerm(BasePermission):
    """
    Chequea cualquier permiso Django declarado en la vista:
    - En la ViewSet define: required_perms_any = ("app_label.codename", ...)
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        perms = getattr(view, "required_perms_any", ()) or ()
        if not perms:
            return True
        return user_has_any_perm(u, perms)
