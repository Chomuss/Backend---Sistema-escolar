from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import (
    ClosureReport,
    GuardianCommunication,
    PlanObjective,
    ProgressReview,
    Referral,
    Session,
    SessionAttendance,
    SupportPlan,
)


# =========================
# Referral
# =========================
class ReferralFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    status = django_filters.CharFilter(field_name="status", lookup_expr="in")
    priority = django_filters.CharFilter(field_name="priority", lookup_expr="in")
    student = django_filters.NumberFilter(field_name="student_id")
    course = django_filters.NumberFilter(field_name="course_id")
    referred_by = django_filters.NumberFilter(field_name="referred_by_id")
    date_from = django_filters.DateTimeFilter(field_name="referred_at", lookup_expr="gte")
    date_to   = django_filters.DateTimeFilter(field_name="referred_at", lookup_expr="lte")

    class Meta:
        model = Referral
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(
            Q(description__icontains=v) |
            Q(student__first_name__icontains=v) | Q(student__last_name__icontains=v)
        )


# =========================
# Plan / Objetivos
# =========================
class PlanFilter(django_filters.FilterSet):
    status = django_filters.CharFilter(field_name="status", lookup_expr="in")
    owner = django_filters.NumberFilter(field_name="owner_id")
    student = django_filters.NumberFilter(field_name="referral__student_id")
    start_from = django_filters.DateFilter(field_name="start_date", lookup_expr="gte")
    start_to   = django_filters.DateFilter(field_name="start_date", lookup_expr="lte")

    class Meta:
        model = SupportPlan
        fields = []


class ObjectiveFilter(django_filters.FilterSet):
    plan = django_filters.NumberFilter(field_name="plan_id")
    domain = django_filters.CharFilter(field_name="domain", lookup_expr="in")
    status = django_filters.CharFilter(field_name="status", lookup_expr="in")
    teacher = django_filters.NumberFilter(field_name="teacher_id")
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = PlanObjective
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(Q(title__icontains=v) | Q(description__icontains=v) | Q(subject__icontains=v))


# =========================
# Sesiones / Asistencia
# =========================
class SessionFilter(django_filters.FilterSet):
    referral = django_filters.NumberFilter(field_name="referral_id")
    plan = django_filters.NumberFilter(field_name="plan_id")
    professional = django_filters.NumberFilter(field_name="professional_id")
    room = django_filters.NumberFilter(field_name="room_id")
    status = django_filters.CharFilter(field_name="status", lookup_expr="in")
    type = django_filters.CharFilter(field_name="type", lookup_expr="in")
    start_from = django_filters.DateTimeFilter(field_name="start", lookup_expr="gte")
    start_to   = django_filters.DateTimeFilter(field_name="start", lookup_expr="lte")
    overlaps_from = django_filters.DateTimeFilter(method="by_overlap_from")
    overlaps_to   = django_filters.DateTimeFilter(method="by_overlap_to")
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = Session
        fields = []

    def search(self, qs, name, value):
        if not value:
            return qs
        v = value.strip()
        return qs.filter(Q(notes__icontains=v) | Q(materials__icontains=v) | Q(homework__icontains=v))

    def by_overlap_from(self, qs, name, value):
        to = self.data.get("overlaps_to")
        if not to:
            return qs
        return qs.filter(Q(start__lt=to) & Q(end__gt=value))

    def by_overlap_to(self, qs, name, value):
        frm = self.data.get("overlaps_from")
        if not frm:
            return qs
        return qs.filter(Q(start__lt=value) & Q(end__gt=frm))


class AttendanceFilter(django_filters.FilterSet):
    session = django_filters.NumberFilter(field_name="session_id")
    student = django_filters.NumberFilter(field_name="student_id")
    mark = django_filters.CharFilter(field_name="mark", lookup_expr="in")

    class Meta:
        model = SessionAttendance
        fields = []


# =========================
# Comunicaciones / Revisiones / Cierre
# =========================
class CommunicationFilter(django_filters.FilterSet):
    referral = django_filters.NumberFilter(field_name="referral_id")
    plan = django_filters.NumberFilter(field_name="plan_id")
    channel = django_filters.CharFilter(field_name="channel", lookup_expr="in")
    audience = django_filters.CharFilter(field_name="audience", lookup_expr="in")
    date_from = django_filters.DateTimeFilter(field_name="communication_at", lookup_expr="gte")
    date_to   = django_filters.DateTimeFilter(field_name="communication_at", lookup_expr="lte")

    class Meta:
        model = GuardianCommunication
        fields = []


class ReviewFilter(django_filters.FilterSet):
    plan = django_filters.NumberFilter(field_name="plan_id")
    outcome = django_filters.CharFilter(field_name="outcome", lookup_expr="in")
    date_from = django_filters.DateTimeFilter(field_name="reviewed_at", lookup_expr="gte")
    date_to   = django_filters.DateTimeFilter(field_name="reviewed_at", lookup_expr="lte")

    class Meta:
        model = ProgressReview
        fields = []


class ClosureFilter(django_filters.FilterSet):
    plan = django_filters.NumberFilter(field_name="plan_id")
    exit_type = django_filters.CharFilter(field_name="exit_type", lookup_expr="in")
    exit_from = django_filters.DateFilter(field_name="exit_date", lookup_expr="gte")
    exit_to   = django_filters.DateFilter(field_name="exit_date", lookup_expr="lte")

    class Meta:
        model = ClosureReport
        fields = []
