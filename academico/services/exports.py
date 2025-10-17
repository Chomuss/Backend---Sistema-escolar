from __future__ import annotations

import csv
from collections.abc import Iterable
from io import StringIO

from ..models import Course, CourseSubject, Enrollment


def export_course_roster_csv(*, course: Course) -> str:
    """
    Exporta a CSV el listado actual de estudiantes activos en el curso.
    Columnas: student_id, full_name, rut, email, phone
    """
    headers = ["student_id", "full_name", "rut", "email", "phone"]
    out = StringIO()
    w = csv.writer(out)
    w.writerow(headers)

    ens = (
        Enrollment.objects
        .select_related("student")
        .filter(course=course, is_active=True)
        .order_by("student__last_name", "student__first_name")
    )
    for en in ens:
        s = en.student
        w.writerow([s.id, s.full_name, s.rut or "", s.email or "", s.phone or ""])
    return out.getvalue()


def export_teacher_load_csv(*, course_subjects: Iterable[CourseSubject]) -> str:
    """
    Exporta a CSV la carga docente por CourseSubject (Course, Subject, TeacherName, WeeklyHours).
    """
    headers = ["course", "subject", "teacher", "weekly_hours", "is_elective", "active"]
    out = StringIO()
    w = csv.writer(out)
    w.writerow(headers)

    for cs in course_subjects:
        teacher = (cs.teacher.get_full_name() or cs.teacher.username) if cs.teacher_id else ""
        w.writerow([str(cs.course), cs.subject.name, teacher, cs.weekly_hours, int(cs.is_elective), int(cs.active)])
    return out.getvalue()
