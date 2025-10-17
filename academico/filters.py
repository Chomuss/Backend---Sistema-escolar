from __future__ import annotations

import django_filters
from django.db.models import Q
from django.utils.timezone import now

from .models import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Subject,
    TeacherAssignment,
)


# ======================================================
# Helper global
# ======================================================
def _bool(v: str | None):
    if v is None:
        return None
    return v.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ======================================================
# Filtros principales
# ======================================================
class AcademicPeriodFilter(django_filters.FilterSet):
    name = django_filters.CharFilter(lookup_expr="icontains")
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = AcademicPeriod
        fields = ["name", "is_active", "start_date", "end_date"]


class SubjectFilter(django_filters.FilterSet):
    code = django_filters.CharFilter(lookup_expr="icontains")
    name = django_filters.CharFilter(lookup_expr="icontains")
    area = django_filters.CharFilter(field_name="area")
    active = django_filters.BooleanFilter(field_name="active")

    class Meta:
        model = Subject
        fields = ["code", "name", "area", "active"]


class CourseFilter(django_filters.FilterSet):
    period = django_filters.ModelChoiceFilter(queryset=AcademicPeriod.objects.all())
    period_name = django_filters.CharFilter(field_name="period__name", lookup_expr="icontains")
    grade = django_filters.NumberFilter(field_name="grade")
    section = django_filters.CharFilter(field_name="section", lookup_expr="iexact")
    homeroom_teacher_username = django_filters.CharFilter(field_name="homeroom_teacher__username", lookup_expr="icontains")
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = Course
        fields = ["period", "period_name", "grade", "section", "is_active"]


class CourseSubjectFilter(django_filters.FilterSet):
    period = django_filters.ModelChoiceFilter(
        field_name="course__period",
        queryset=AcademicPeriod.objects.all(),
    )
    period_name = django_filters.CharFilter(field_name="course__period__name", lookup_expr="icontains")
    course = django_filters.ModelChoiceFilter(queryset=Course.objects.all())
    subject = django_filters.ModelChoiceFilter(queryset=Subject.objects.all())
    subject_code = django_filters.CharFilter(field_name="subject__code", lookup_expr="icontains")
    subject_name = django_filters.CharFilter(field_name="subject__name", lookup_expr="icontains")
    teacher_username = django_filters.CharFilter(field_name="teacher__username", lookup_expr="icontains")
    active = django_filters.BooleanFilter(field_name="active")

    class Meta:
        model = CourseSubject
        fields = [
            "course",
            "subject",
            "period",
            "period_name",
            "subject_code",
            "subject_name",
            "teacher_username",
            "active",
        ]


class TeacherAssignmentFilter(django_filters.FilterSet):
    teacher = django_filters.CharFilter(field_name="teacher__username", lookup_expr="icontains")
    role = django_filters.CharFilter(field_name="role")
    active = django_filters.BooleanFilter(method="filter_active")

    class Meta:
        model = TeacherAssignment
        fields = ["teacher", "role", "active"]

    def filter_active(self, queryset, name, value):
        today = now().date()
        if _bool(str(value)):
            return queryset.filter(start_date__lte=today).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        return queryset


class AcademicCalendarEventFilter(django_filters.FilterSet):
    period = django_filters.ModelChoiceFilter(queryset=AcademicPeriod.objects.all())
    period_name = django_filters.CharFilter(field_name="period__name", lookup_expr="icontains")
    event_type = django_filters.CharFilter(field_name="event_type")
    start_after = django_filters.DateTimeFilter(field_name="start", lookup_expr="gte")
    start_before = django_filters.DateTimeFilter(field_name="start", lookup_expr="lte")

    class Meta:
        model = AcademicCalendarEvent
        fields = ["period", "period_name", "event_type", "start_after", "start_before"]
