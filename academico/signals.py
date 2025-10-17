from __future__ import annotations

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from usuarios.models import User

from .models import (
    AcademicPeriod,
    Course,
    CourseSubject,
    Enrollment,
    TeacherAssignment,
)


# ======================================================
# 1. Control de activación de períodos
# ======================================================
@receiver(pre_save, sender=AcademicPeriod)
def ensure_unique_active_period(sender, instance: AcademicPeriod, **kwargs):
    """
    Asegura que sólo exista un periodo activo a la vez.
    Desactiva los demás antes de guardar el nuevo activo.
    """
    if instance.is_active:
        others = AcademicPeriod.objects.exclude(pk=instance.pk).filter(is_active=True)
        if others.exists():
            others.update(is_active=False)


# ======================================================
# 2. Sincronización de cursos al cerrar periodo
# ======================================================
@receiver(post_save, sender=AcademicPeriod)
def deactivate_courses_when_period_closed(sender, instance: AcademicPeriod, **kwargs):
    """
    Si un período pasa a inactivo, desactiva cursos y matrículas asociadas.
    """
    if not instance.is_active:
        related_courses = Course.objects.filter(period=instance, is_active=True)
        related_enrollments = Enrollment.objects.filter(course__period=instance, is_active=True)
        count_c = related_courses.update(is_active=False)
        count_e = related_enrollments.update(is_active=False)
        if count_c or count_e:
            print(f"[Acad] Cerrado periodo {instance.name}: {count_c} cursos y {count_e} matrículas desactivadas.")


# ======================================================
# 3. Sincronización docente (al modificar CourseSubject o TeacherAssignment)
# ======================================================
@receiver(post_save, sender=CourseSubject)
def ensure_teacher_assignment_exists(sender, instance: CourseSubject, created, **kwargs):
    """
    Si se asigna un docente a CourseSubject y no existe registro en TeacherAssignment, lo crea.
    """
    if instance.teacher:
        exists = TeacherAssignment.objects.filter(
            course_subject=instance,
            teacher=instance.teacher,
            end_date__isnull=True
        ).exists()
        if not exists:
            TeacherAssignment.objects.create(
                course_subject=instance,
                teacher=instance.teacher,
                start_date=timezone.localdate()
            )


@receiver(pre_save, sender=CourseSubject)
def clear_teacher_if_inactive(sender, instance: CourseSubject, **kwargs):
    """
    Si el docente está inactivo o ya no es 'teacher', se remueve automáticamente.
    """
    if instance.teacher_id:
        try:
            teacher = User.objects.get(pk=instance.teacher_id)
            if not teacher.is_active or not getattr(teacher, "is_teacher", False):
                instance.teacher = None
        except User.DoesNotExist:
            instance.teacher = None


# ======================================================
# 4. Limpieza de matrículas vencidas (por fecha)
# ======================================================
@receiver(post_save, sender=Enrollment)
def deactivate_expired_enrollments(sender, instance: Enrollment, **kwargs):
    """
    Desactiva automáticamente una matrícula si la fecha de fin ya pasó.
    """
    today = timezone.localdate()
    if instance.end_date and instance.end_date < today and instance.is_active:
        instance.is_active = False
        instance.save(update_fields=["is_active"])
