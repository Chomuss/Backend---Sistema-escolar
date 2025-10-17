# apps/academico/permissions.py
from __future__ import annotations

from rest_framework import permissions

# ======================================================
# Permisos base
# ======================================================

class IsAdminOrReadOnly(permissions.BasePermission):
    """
    Lectura para usuarios autenticados; escritura solo para staff administrativo.
    """
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_staff)


class IsAcademicStaff(permissions.BasePermission):
    """
    Acceso completo a usuarios con rol académico:
    - Staff (superuser o is_staff)
    - Miembros de grupos 'utp' o 'direccion'
    """
    def has_permission(self, request, view):
        u = request.user
        if not u or not u.is_authenticated:
            return False
        return (
            u.is_staff
            or u.groups.filter(name__in=["utp", "direccion"]).exists()
        )


class IsTeacherOfObject(permissions.BasePermission):
    """
    Permite acceso si el usuario es docente asignado
    a la entidad (CourseSubject, TeacherAssignment, Course, etc.).
    """
    def has_object_permission(self, request, view, obj):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        # CourseSubject o TeacherAssignment
        if getattr(obj, "teacher_id", None) == u.id:
            return True

        # Course (profesor jefe o que imparte una asignatura del curso)
        if getattr(obj, "homeroom_teacher_id", None) == u.id:
            return True
        if hasattr(obj, "course_subjects") and obj.course_subjects.filter(teacher=u).exists():
            return True

        return False


class IsGuardianOfStudent(permissions.BasePermission):
    """
    Permite acceso si el usuario es apoderado del estudiante o de
    una instancia asociada a ese estudiante (Enrollment, Observation, etc.).
    """
    def has_object_permission(self, request, view, obj):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        # Student directo
        if hasattr(obj, "guardians") and obj.guardians.filter(id=u.id).exists():
            return True

        # Enrollment u objeto con .student
        if hasattr(obj, "student") and getattr(obj, "student", None):
            s = obj.student
            if s and s.guardians.filter(id=u.id).exists():
                return True

        return False


# ======================================================
# Permisos combinados
# ======================================================

class IsTeacherOrAcademicStaff(permissions.BasePermission):
    """
    Acceso si el usuario es docente o personal académico (UTP/Dirección).
    """
    def has_permission(self, request, view):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        if u.is_staff:
            return True
        if u.groups.filter(name__in=["utp", "direccion"]).exists():
            return True
        return getattr(u, "is_teacher", False)


class AcademicReadOnlyOrTeacherEdit(permissions.BasePermission):
    """
    Lectura abierta a usuarios autenticados.
    Edición limitada a docentes, UTP o Dirección.
    """
    def has_permission(self, request, view):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        if request.method in permissions.SAFE_METHODS:
            return True

        if u.is_staff or u.groups.filter(name__in=["utp", "direccion"]).exists():
            return True
        return getattr(u, "is_teacher", False)


# ======================================================
# Permisos avanzados para Students / Enrollments
# ======================================================

class IsGuardianOrStaff(permissions.BasePermission):
    """
    Permite acceso si el usuario es apoderado del estudiante o personal académico.
    Ideal para vistas StudentViewSet o EnrollmentViewSet.
    """
    def has_object_permission(self, request, view, obj):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        # Staff y UTP siempre tienen permiso
        if u.is_staff or u.groups.filter(name__in=["utp", "direccion"]).exists():
            return True

        # Guardian del propio estudiante
        if hasattr(obj, "guardians") and obj.guardians.filter(id=u.id).exists():
            return True

        # Enrollment u objeto con relación a estudiante
        if hasattr(obj, "student"):
            s = getattr(obj, "student", None)
            if s and s.guardians.filter(id=u.id).exists():
                return True

        return False

    def has_permission(self, request, view):
        """
        Permite lectura global a staff o docentes.
        """
        u = request.user
        if not u or not u.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return u.is_staff or u.groups.filter(name__in=["utp", "direccion"]).exists()


class IsTeacherOrGuardian(permissions.BasePermission):
    """
    Lectura permitida a docentes y apoderados; edición reservada a staff.
    """
    def has_permission(self, request, view):
        u = request.user
        if not u or not u.is_authenticated:
            return False

        if request.method in permissions.SAFE_METHODS:
            return getattr(u, "is_teacher", False) or getattr(u, "is_guardian", False) or u.is_staff
        return u.is_staff
