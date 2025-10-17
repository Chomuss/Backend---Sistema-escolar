from rest_framework.exceptions import ValidationError

from asistencia.models import AttendanceStatus


def validate_session_not_closed(session):
    """
    Evita modificar sesiones cerradas.
    """
    if session.is_closed:
        raise ValidationError("La sesión ya está cerrada; no se puede modificar.")


def validate_valid_status(status):
    """
    Verifica que el estado de asistencia sea válido.
    """
    if status not in AttendanceStatus.values:
        raise ValidationError(f"Estado de asistencia inválido: {status}")


def validate_teacher_permission(user, session):
    """
    Comprueba que el usuario pueda editar la sesión.
    """
    if not user.is_authenticated:
        raise ValidationError("Debe estar autenticado para modificar una sesión.")
    if not user.is_staff:
        from academico.models import TeacherAssignment
        has_perm = TeacherAssignment.objects.filter(
            teacher=user,
            course_subject=session.course_subject,
        ).exists()
        if not has_perm:
            raise ValidationError("No tiene permiso para modificar esta sesión.")
