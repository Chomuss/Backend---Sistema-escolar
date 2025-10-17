from __future__ import annotations

from django.db import models
from django.utils.timezone import now
from rest_framework import permissions


def user_is_teacher_of_course_subject(user, course_subject_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    try:
        from academico.models import TeacherAssignment
    except Exception:
        return user.is_staff

    today = now().date()
    return TeacherAssignment.objects.filter(
        teacher=user,
        course_subject_id=course_subject_id,
        start_date__lte=today
    ).filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=today)).exists()


class IsReaderAnyoneWriterAdminOrTeacher(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        if request.user and request.user.is_staff:
            return True

        from horarios.models import ScheduleException, TeacherAvailability, TimeBlock, WeeklySlot

        if isinstance(obj, WeeklySlot):
            return user_is_teacher_of_course_subject(request.user, obj.course_subject_id)

        if isinstance(obj, ScheduleException):
            return user_is_teacher_of_course_subject(request.user, obj.weekly_slot.course_subject_id)

        if isinstance(obj, (TimeBlock, TeacherAvailability)):
            return False

        return False


class StaffWriteOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return bool(request.user and request.user.is_staff)

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return bool(request.user and request.user.is_staff)
