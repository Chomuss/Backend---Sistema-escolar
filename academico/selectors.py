from __future__ import annotations

from django.db.models import Q, QuerySet
from django.utils.timezone import now

from .models import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Enrollment,
    Student,
    Subject,
    TeacherAssignment,
)


# ======================================================
# AcademicPeriod
# ======================================================
def get_current_period() -> AcademicPeriod | None:
    """
    Retorna el período académico marcado como is_active=True (o None si no hay).
    """
    return AcademicPeriod.objects.active().first()


def get_period_by_id_or_name(key: str | int) -> AcademicPeriod | None:
    """
    Busca período por ID (int o str dígito) o por nombre exacto (str).
    """
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        return AcademicPeriod.objects.filter(id=int(key)).first()
    return AcademicPeriod.objects.filter(name=str(key)).first()


def list_periods(*, active: bool | None = None) -> QuerySet[AcademicPeriod]:
    qs = AcademicPeriod.objects.all().order_by("-start_date", "name")
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs


# ======================================================
# Course
# ======================================================
def course_queryset_base() -> QuerySet[Course]:
    return (
        Course.objects
        .select_related("period", "homeroom_teacher")
        .all()
    )


def get_course_by_nk(*, period_key: str | int, grade: int, section: str) -> Course | None:
    """
    period_key: ID o nombre del período
    grade: entero (0..13)
    section: 'A', 'B', etc. (se normaliza a upper())
    """
    period = get_period_by_id_or_name(period_key)
    if not period:
        return None
    return (
        course_queryset_base()
        .filter(period=period, grade=grade, section=str(section).upper())
        .first()
    )


def list_courses(
    *,
    period: str | int | None = None,
    grade: int | None = None,
    section: str | None = None,
    active: bool | None = None,
    search: str | None = None,
) -> QuerySet[Course]:
    """
    Filtro flexible de cursos. 'period' acepta ID o nombre.
    'search' busca por alias/section/period_name.
    """
    qs = course_queryset_base()
    if period is not None:
        p = get_period_by_id_or_name(period)
        qs = qs.filter(period=p) if p else qs.none()
    if grade is not None:
        qs = qs.filter(grade=grade)
    if section:
        qs = qs.filter(section=str(section).upper())
    if active is not None:
        qs = qs.filter(is_active=active)
    if search:
        v = search.strip()
        qs = qs.filter(
            Q(alias__icontains=v) |
            Q(section__icontains=v) |
            Q(period__name__icontains=v)
        )
    return qs


# ======================================================
# Subject
# ======================================================
def subject_queryset_base() -> QuerySet[Subject]:
    return Subject.objects.all()


def get_subject_by_code(code: str) -> Subject | None:
    return subject_queryset_base().filter(code=str(code).strip()).first()


def list_subjects(*, area: str | None = None, active: bool | None = None, search: str | None = None) -> QuerySet[Subject]:
    qs = subject_queryset_base()
    if area:
        qs = qs.filter(area=area)
    if active is not None:
        qs = qs.filter(active=active)
    if search:
        v = search.strip()
        qs = qs.filter(Q(name__icontains=v) | Q(short_name__icontains=v) | Q(code__icontains=v))
    return qs.order_by("name")


# ======================================================
# CourseSubject
# ======================================================
def course_subject_queryset_base() -> QuerySet[CourseSubject]:
    return (
        CourseSubject.objects
        .select_related("course", "course__period", "subject", "teacher")
        .all()
    )


def list_course_subjects(
    *,
    course: int | None = None,
    subject: int | None = None,
    period: str | int | None = None,
    subject_code: str | None = None,
    subject_name_icontains: str | None = None,
    teacher_username_icontains: str | None = None,
    active: bool | None = None,
) -> QuerySet[CourseSubject]:
    qs = course_subject_queryset_base()
    if course is not None:
        qs = qs.filter(course_id=course)
    if subject is not None:
        qs = qs.filter(subject_id=subject)
    if period is not None:
        p = get_period_by_id_or_name(period)
        qs = qs.filter(course__period=p) if p else qs.none()
    if subject_code:
        qs = qs.filter(subject__code__icontains=subject_code.strip())
    if subject_name_icontains:
        qs = qs.filter(subject__name__icontains=subject_name_icontains.strip())
    if teacher_username_icontains:
        qs = qs.filter(teacher__username__icontains=teacher_username_icontains.strip())
    if active is not None:
        qs = qs.filter(active=active)
    return qs


def list_course_subjects_for_student(student_id: int) -> QuerySet[CourseSubject]:
    """
    Retorna las CourseSubject en las que participa el estudiante vía M2M.
    """
    return (
        course_subject_queryset_base()
        .filter(students__id=student_id)
        .distinct()
    )


# ======================================================
# TeacherAssignment (cargas docentes)
# ======================================================
def teacher_assignment_queryset_base() -> QuerySet[TeacherAssignment]:
    return (
        TeacherAssignment.objects
        .select_related("course_subject", "course_subject__course", "course_subject__subject", "teacher")
        .all()
    )


def list_teacher_assignments(
    *,
    teacher_id: int | None = None,
    course_subject_id: int | None = None,
    role: str | None = None,
    only_active_today: bool = False,
) -> QuerySet[TeacherAssignment]:
    qs = teacher_assignment_queryset_base()
    if teacher_id is not None:
        qs = qs.filter(teacher_id=teacher_id)
    if course_subject_id is not None:
        qs = qs.filter(course_subject_id=course_subject_id)
    if role:
        qs = qs.filter(role=role)
    if only_active_today:
        today = now().date()
        qs = qs.filter(start_date__lte=today).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
    return qs.order_by("-start_date")


def list_active_course_subjects_for_teacher(
    teacher_id: int,
    *,
    period: str | int | None = None,
) -> QuerySet[CourseSubject]:
    """
    Devuelve las CourseSubject “vigentes” del docente (según TeacherAssignment activo hoy).
    """
    today = now().date()
    active_assignments = (
        teacher_assignment_queryset_base()
        .filter(teacher_id=teacher_id, start_date__lte=today)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .values_list("course_subject_id", flat=True)
    )
    qs = course_subject_queryset_base().filter(id__in=active_assignments, active=True)
    if period is not None:
        p = get_period_by_id_or_name(period)
        qs = qs.filter(course__period=p) if p else qs.none()
    return qs


# ======================================================
# Academic Calendar
# ======================================================
def list_calendar_events(
    *,
    period: str | int | None = None,
    event_type: str | None = None,
    start_after=None,
    start_before=None,
) -> QuerySet[AcademicCalendarEvent]:
    qs = AcademicCalendarEvent.objects.select_related("period").all()
    if period is not None:
        p = get_period_by_id_or_name(period)
        qs = qs.filter(period=p) if p else qs.none()
    if event_type:
        qs = qs.filter(event_type=event_type)
    if start_after is not None:
        qs = qs.filter(start__gte=start_after)
    if start_before is not None:
        qs = qs.filter(start__lte=start_before)
    return qs.order_by("start")


# ======================================================
# Students & Enrollments
# ======================================================
def student_queryset_base() -> QuerySet[Student]:
    return Student.objects.all()


def get_student_by_id(student_id: int) -> Student | None:
    return student_queryset_base().filter(id=student_id).first()


def list_students(
    *,
    active: bool | None = None,
    search: str | None = None,
    guardian_id: int | None = None,
) -> QuerySet[Student]:
    qs = student_queryset_base()
    if active is not None:
        qs = qs.filter(is_active=active)
    if guardian_id is not None:
        qs = qs.filter(guardians__id=guardian_id)
    if search:
        v = search.strip()
        qs = qs.filter(Q(first_name__icontains=v) | Q(last_name__icontains=v) | Q(rut__icontains=v))
    return qs.order_by("last_name", "first_name", "id")


def enrollment_queryset_base() -> QuerySet[Enrollment]:
    return (
        Enrollment.objects
        .select_related("student", "course", "course__period")
        .all()
    )


def get_current_enrollment(student_id: int) -> Enrollment | None:
    return (
        enrollment_queryset_base()
        .filter(student_id=student_id, is_active=True)
        .order_by("-start_date", "-id")
        .first()
    )


def list_enrollments(
    *,
    student_id: int | None = None,
    course_id: int | None = None,
    active: bool | None = None,
) -> QuerySet[Enrollment]:
    qs = enrollment_queryset_base()
    if student_id is not None:
        qs = qs.filter(student_id=student_id)
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs.order_by("-start_date", "-id")
