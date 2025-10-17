from __future__ import annotations

from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ..models import Course, Enrollment, Student


@transaction.atomic
def enroll_student(*, student: Student, course: Course, start_date=None, notes: str = "") -> Enrollment:
    """
    Crea/activa la matrícula vigente del estudiante en un `course`.
    - Desactiva cualquier matrícula activa previa (respetando fechas).
    - Garantiza la unicidad de matrícula activa por Student.
    """
    start_date = start_date or timezone.localdate()

    # Si ya está activo en el mismo curso, no duplica
    current = (
        Enrollment.objects
        .select_for_update()
        .filter(student=student, is_active=True)
        .order_by("-start_date", "-id")
        .first()
    )
    if current and current.course_id == course.id:
        return current

    # Desactiva matrícula activa anterior (si existe)
    if current:
        current.is_active = False
        if current.end_date is None or current.end_date < start_date:
            current.end_date = start_date
        current.save(update_fields=["is_active", "end_date", "updated_at"])

    # Crea nueva matrícula
    en = Enrollment.objects.create(
        student=student,
        course=course,
        start_date=start_date,
        is_active=True,
        notes=notes or "",
    )
    return en


@transaction.atomic
def end_enrollment(*, enrollment: Enrollment, end_date=None, reason_note: str = "") -> Enrollment:
    """
    Finaliza una matrícula (por retiro/cambio). No crea otra, solo cierra.
    """
    end_date = end_date or timezone.localdate()
    if not enrollment.is_active:
        return enrollment
    if end_date < enrollment.start_date:
        raise ValidationError("La fecha de término no puede ser anterior al inicio.")
    enrollment.is_active = False
    enrollment.end_date = end_date
    if reason_note:
        enrollment.notes = (enrollment.notes or "")
        if reason_note not in enrollment.notes:
            enrollment.notes = f"{enrollment.notes} | {reason_note}".strip(" |")
    enrollment.save(update_fields=["is_active", "end_date", "notes", "updated_at"])
    return enrollment


@transaction.atomic
def transfer_enrollment(
    *,
    student: Student,
    from_enrollment: Enrollment | None,
    to_course: Course,
    transfer_date=None,
    note: str = "Traslado interno",
) -> tuple[Enrollment | None, Enrollment]:
    """
    Traslada a un estudiante desde una matrícula (opcional) hacia `to_course`.
    Devuelve (matrícula_cerrada, matrícula_nueva).
    """
    transfer_date = transfer_date or timezone.localdate()

    # Cierra si corresponde
    closed = None
    if from_enrollment and from_enrollment.is_active:
        closed = end_enrollment(enrollment=from_enrollment, end_date=transfer_date, reason_note=note)

    # Activa nueva
    new = enroll_student(student=student, course=to_course, start_date=transfer_date, notes=note)
    return closed, new


@transaction.atomic
def bulk_enroll_students(
    *,
    students: Iterable[Student],
    course: Course,
    start_date=None,
    note: str = "Matrícula masiva",
) -> list[int]:
    """
    Matricula masivamente a una lista/iterable de estudiantes a `course`.
    Retorna lista de IDs de Enrollment creadas/activadas.
    """
    start_date = start_date or timezone.localdate()
    created_ids: list[int] = []

    for st in students:
        en = enroll_student(student=st, course=course, start_date=start_date, notes=note)
        created_ids.append(en.id)

    return created_ids


@transaction.atomic
def promote_students_to_next_course(
    *,
    source_course: Course,
    target_course: Course,
    date=None,
    note: str = "Promoción de curso",
) -> list[int]:
    """
    Promueve a TODOS los alumnos activos del `source_course` al `target_course`.
    - Cierra sus matrículas activas en source.
    - Abre/activa matrícula en target.
    Retorna lista de IDs de Enrollment nuevas en el target.
    """
    date = date or timezone.localdate()
    result: list[int] = []

    active_ens = (
        Enrollment.objects
        .select_for_update()
        .filter(course=source_course, is_active=True)
        .select_related("student")
    )
    for en in active_ens:
        end_enrollment(enrollment=en, end_date=date, reason_note=note)
        new_en = enroll_student(student=en.student, course=target_course, start_date=date, notes=note)
        result.append(new_en.id)
    return result
