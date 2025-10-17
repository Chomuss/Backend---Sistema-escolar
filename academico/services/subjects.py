from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from ..models import Course, CourseSubject, Subject


def _resolve_course(period, grade, section) -> Course | None:
    return Course.objects.filter(period=period, grade=grade, section=str(section).upper()).first()


@transaction.atomic
def upsert_course_subject(
    *,
    course: Course,
    subject: Subject,
    weekly_hours: int = 2,
    is_elective: bool = False,
    active: bool = True,
) -> CourseSubject:
    """
    Crea o actualiza la tupla CourseSubject para el curso/asignatura.
    """
    cs, created = CourseSubject.objects.get_or_create(
        course=course, subject=subject,
        defaults={"weekly_hours": weekly_hours, "is_elective": is_elective, "active": active},
    )
    if not created:
        changed = False
        if cs.weekly_hours != weekly_hours:
            cs.weekly_hours = weekly_hours
            changed = True
        if cs.is_elective != is_elective:
            cs.is_elective = is_elective
            changed = True
        if cs.active != active:
            cs.active = active
            changed = True
        if changed:
            cs.full_clean()
            cs.save()
    return cs


@transaction.atomic
def bulk_upsert_course_subjects(items: Iterable[dict[str, Any]]) -> tuple[list[int], list[dict[str, Any]]]:
    """
    items: iterables con llaves:
      - course (Course) o (period, grade, section) RESUELTOS antes de llamar
      - subject (Subject)
      - weekly_hours (opcional)
      - is_elective (opcional)
      - active (opcional)
    Devuelve (ok_ids, errores[{index, error}]).
    """
    ok_ids: list[int] = []
    errors: list[dict[str, Any]] = []

    for idx, it in enumerate(items):
        try:
            course: Course = it["course"]
            subject: Subject = it["subject"]
            weekly_hours = int(it.get("weekly_hours", 2))
            is_elective = bool(it.get("is_elective", False))
            active = bool(it.get("active", True))

            if not course.is_active:
                raise ValidationError("El curso está inactivo.")
            if not subject.active:
                raise ValidationError("La asignatura está inactiva.")

            cs = upsert_course_subject(
                course=course,
                subject=subject,
                weekly_hours=weekly_hours,
                is_elective=is_elective,
                active=active,
            )
            ok_ids.append(cs.id)
        except Exception as e:
            errors.append({"index": idx, "error": str(e)})
    return ok_ids, errors


@transaction.atomic
def set_course_subject_teacher(*, course_subject: CourseSubject, teacher) -> CourseSubject:
    """
    Asigna/actualiza el docente responsable (campo directo en CourseSubject).
    (Independiente de TeacherAssignment; esto sirve para vista rápida).
    """
    course_subject.teacher = teacher
    course_subject.full_clean()
    course_subject.save(update_fields=["teacher", "updated_at"])
    return course_subject


@transaction.atomic
def clear_course_subject_teacher(*, course_subject: CourseSubject) -> CourseSubject:
    course_subject.teacher = None
    course_subject.save(update_fields=["teacher", "updated_at"])
    return course_subject
