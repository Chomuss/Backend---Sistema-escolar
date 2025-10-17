from __future__ import annotations

from django.db import transaction

from ..models import Course


@transaction.atomic
def set_homeroom_teacher(*, course: Course, teacher) -> Course:
    """
    Define o cambia el profesor jefe del curso.
    """
    course.homeroom_teacher = teacher
    course.full_clean()
    course.save(update_fields=["homeroom_teacher", "updated_at"])
    return course


@transaction.atomic
def archive_course(*, course: Course) -> Course:
    """
    Marca el curso como inactivo (no elimina).
    """
    if not course.is_active:
        return course
    course.is_active = False
    course.save(update_fields=["is_active", "updated_at"])
    return course


@transaction.atomic
def reactivate_course(*, course: Course) -> Course:
    """
    Reactiva un curso inactivo.
    """
    if course.is_active:
        return course
    course.is_active = True
    course.full_clean()
    course.save(update_fields=["is_active", "updated_at"])
    return course
