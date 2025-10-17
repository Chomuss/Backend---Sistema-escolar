from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ..models import CourseSubject, TeacherAssignment, TeacherRole


@transaction.atomic
def assign_teacher_to_course_subject(
    *,
    course_subject: CourseSubject,
    teacher,
    role: str = TeacherRole.TITULAR,
    start_date=None,
    end_date=None,
) -> TeacherAssignment:
    """
    Crea una asignación docente para un CourseSubject.
    - Previene duplicados exactos (model constraint ya lo refuerza).
    - Si role=TITULAR y quieres exclusividad, usa set_exclusive_titular_for_course_subject.
    """
    start_date = start_date or timezone.localdate()
    if end_date and end_date < start_date:
        raise ValidationError("La fecha de fin no puede ser anterior al inicio.")

    ta, created = TeacherAssignment.objects.get_or_create(
        course_subject=course_subject,
        teacher=teacher,
        start_date=start_date,
        defaults={"role": role, "end_date": end_date},
    )
    if not created:
        # Actualiza rol/fin si cambiaron
        changed = False
        if ta.role != role:
            ta.role = role
            changed = True
        if ta.end_date != end_date:
            ta.end_date = end_date
            changed = True
        if changed:
            ta.full_clean()
            ta.save()
    return ta


@transaction.atomic
def end_teacher_assignment(*, assignment: TeacherAssignment, end_date=None) -> TeacherAssignment:
    end_date = end_date or timezone.localdate()
    if assignment.end_date and assignment.end_date <= end_date:
        return assignment
    if end_date < assignment.start_date:
        raise ValidationError("La fecha de fin no puede ser anterior al inicio.")
    assignment.end_date = end_date
    assignment.full_clean()
    assignment.save(update_fields=["end_date", "updated_at"])
    return assignment


@transaction.atomic
def set_exclusive_titular_for_course_subject(
    *,
    course_subject: CourseSubject,
    teacher,
    start_date=None,
) -> TeacherAssignment:
    """
    Marca al `teacher` como **único Titular** para el CourseSubject desde start_date,
    cerrando (end_date=start_date) otros Titulares activos.
    """
    start_date = start_date or timezone.localdate()

    # Cerrar otros titulares activos
    active_titular = (
        TeacherAssignment.objects
        .select_for_update()
        .filter(course_subject=course_subject, role=TeacherRole.TITULAR, end_date__isnull=True)
    )
    for ta in active_titular:
        if ta.teacher_id != getattr(teacher, "id", None):
            end_teacher_assignment(assignment=ta, end_date=start_date)

    # Crear/actualizar el titular requerido
    return assign_teacher_to_course_subject(
        course_subject=course_subject,
        teacher=teacher,
        role=TeacherRole.TITULAR,
        start_date=start_date,
    )
