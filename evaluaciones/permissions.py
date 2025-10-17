from django.db import models
from django.utils.timezone import now
from rest_framework import permissions


# ==========================================================
# Helpers de rol y contexto académico
# ==========================================================
def user_is_teacher_of_course_subject(user, course_subject_id: int) -> bool:
    """
    Determina si el usuario es docente asignado a un Curso–Asignatura.
    Retorna True si:
      - Es superusuario o staff
      - Tiene una asignación docente activa (TeacherAssignment)
    """
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_staff", False) or getattr(user, "username", "") == "sistema":
        return True

    try:
        from academico.models import TeacherAssignment
    except Exception:
        return False

    today = now().date()
    return TeacherAssignment.objects.filter(
        teacher=user,
        course_subject_id=course_subject_id,
        start_date__lte=today
    ).filter(
        models.Q(end_date__isnull=True) | models.Q(end_date__gte=today)
    ).exists()


def user_is_student_of_course_subject(user, course_subject_id: int) -> bool:
    """
    Determina si el usuario (estudiante) pertenece al Curso–Asignatura indicado.
    """
    if not user or not user.is_authenticated:
        return False

    try:
        from academico.models import CourseSubject, Enrollment
    except Exception:
        return False

    try:
        cs = CourseSubject.objects.get(id=course_subject_id)
    except CourseSubject.DoesNotExist:
        return False

    return Enrollment.objects.filter(
        student__user=user,
        course=cs.course,
        is_active=True
    ).exists()


# ==========================================================
# Permiso general para Evaluaciones
# ==========================================================
class IsReaderAnyoneWriterAdminOrTeacher(permissions.BasePermission):
    """
    Lectura: permitida para cualquier usuario autenticado.
    Escritura: permitida solo para docentes asignados o administradores.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        # Lectura universal
        if request.method in permissions.SAFE_METHODS:
            return True

        # Escritura solo docentes/admin
        if getattr(request.user, "is_staff", False) or getattr(request.user, "username", "") == "sistema":
            return True

        # Evaluación directa o indirecta
        course_subject_id = getattr(obj, "course_subject_id", None)
        if not course_subject_id and hasattr(obj, "evaluation"):
            course_subject_id = getattr(obj.evaluation, "course_subject_id", None)
        if not course_subject_id and hasattr(obj, "student"):
            enrollment = getattr(obj.student, "current_enrollment", None)
            if enrollment:
                course_subject_id = getattr(enrollment.course, "id", None)

        return user_is_teacher_of_course_subject(request.user, course_subject_id)


# ==========================================================
# Permiso para notas (EvaluationGrade)
# ==========================================================
class IsOwnerOrTeacher(permissions.BasePermission):
    """
    Lectura:
      - El estudiante dueño de la nota
      - El docente del curso
      - El administrador
    Escritura:
      - Solo el docente asignado o administrador
    """

    def has_object_permission(self, request, view, obj):
        # Lectura
        if request.method in permissions.SAFE_METHODS:
            if hasattr(obj, "student") and getattr(obj.student, "user_id", None) == request.user.id:
                return True
            return (
                user_is_teacher_of_course_subject(request.user, obj.evaluation.course_subject_id)
                or getattr(request.user, "is_staff", False)
            )

        # Escritura
        return (
            user_is_teacher_of_course_subject(request.user, obj.evaluation.course_subject_id)
            or getattr(request.user, "is_staff", False)
        )


# ==========================================================
# Permiso para cierres de periodo (PeriodClosure)
# ==========================================================
class IsAdminOrReadOnly(permissions.BasePermission):
    """
    Permite lectura a todos los usuarios autenticados.
    Solo administradores (is_staff) pueden crear, cerrar o reabrir periodos.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and getattr(request.user, "is_staff", False))
