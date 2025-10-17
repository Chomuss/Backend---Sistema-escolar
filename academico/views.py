from __future__ import annotations

import csv
from io import StringIO

from django.db import models, transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.timezone import now
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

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
from .permissions import (
    AcademicReadOnlyOrTeacherEdit,
    IsAcademicStaff,
)
from .serializers import (
    AcademicCalendarEventSerializer,
    AcademicPeriodSerializer,
    CourseReadSerializer,
    CourseSubjectReadSerializer,
    CourseSubjectWriteSerializer,
    CourseWriteSerializer,
    EnrollmentSerializer,
    StudentSerializer,
    SubjectSerializer,
    TeacherAssignmentSerializer,
)


# =====================================================
# Base genérica con soporte multi-serializer
# =====================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    """
    BaseViewSet con selección dinámica de serializer por acción.
    """
    serializer_action_classes: dict[str, type] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(q: str | None):
        if q is None:
            return None
        return q.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# =====================================================
# Periodo Académico
# =====================================================
class AcademicPeriodViewSet(SmartModelViewSet):
    queryset = AcademicPeriod.objects.all().order_by("-start_date", "name")
    serializer_class = AcademicPeriodSerializer
    permission_classes = [IsAcademicStaff]
    search_fields = ("name",)
    ordering_fields = ("start_date", "end_date", "name", "is_active")
    ordering = ("-start_date",)

    @action(detail=False, methods=["get"], url_path="current")
    def current(self, request):
        """Retorna el período académico activo."""
        obj = AcademicPeriod.objects.active().first()
        ser = self.get_serializer(obj)
        return Response(ser.data if obj else None)

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        """Activa este período y desactiva los demás."""
        if not request.user.is_staff:
            raise ValidationError("Solo administradores pueden activar periodos.")
        with transaction.atomic():
            AcademicPeriod.objects.update(is_active=False)
            period = self.get_object()
            period.is_active = True
            period.full_clean()
            period.save(update_fields=["is_active"])
        return Response({"status": "activated", "id": period.id}, status=status.HTTP_200_OK)


# =====================================================
# Asignaturas (Subjects)
# =====================================================
class SubjectViewSet(SmartModelViewSet):
    queryset = Subject.objects.all().order_by("name")
    serializer_class = SubjectSerializer
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("name", "short_name", "code")
    ordering_fields = ("name", "area", "active", "code")
    ordering = ("name",)

    def get_queryset(self):
        qs = super().get_queryset()
        area = self.request.query_params.get("area")
        active = self._bool(self.request.query_params.get("active"))
        if area:
            qs = qs.filter(area=area)
        if active is not None:
            qs = qs.filter(active=active)
        return qs


# =====================================================
# Cursos
# =====================================================
class CourseViewSet(SmartModelViewSet):
    queryset = Course.objects.select_related("period", "homeroom_teacher").all()
    serializer_class = CourseReadSerializer
    serializer_action_classes = {
        "create": CourseWriteSerializer,
        "update": CourseWriteSerializer,
        "partial_update": CourseWriteSerializer,
    }
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("section", "alias", "period__name")
    ordering_fields = ("period__start_date", "grade", "section", "capacity", "is_active")
    ordering = ("period__start_date", "grade", "section")

    def perform_create(self, serializer):
        period = serializer.validated_data.get("period")
        if not period.is_active:
            raise ValidationError("No se pueden crear cursos en un período inactivo.")
        serializer.save()

    def perform_update(self, serializer):
        period = serializer.validated_data.get("period", serializer.instance.period)
        if not period.is_active:
            raise ValidationError("No se pueden modificar cursos de un período inactivo.")
        serializer.save()

    def get_queryset(self):
        qs = super().get_queryset()
        period = self.request.query_params.get("period")
        grade = self.request.query_params.get("grade")
        active = self._bool(self.request.query_params.get("active"))
        if period:
            qs = qs.filter(period_id=period) if period.isdigit() else qs.filter(period__name=period)
        if grade is not None:
            qs = qs.filter(grade=grade)
        if active is not None:
            qs = qs.filter(is_active=active)
        return qs

    # ---------------------------
    # Acciones de gestión
    # ---------------------------
    @action(detail=True, methods=["get"], url_path="roster")
    def roster(self, request, pk=None):
        """
        Lista de estudiantes activos del curso (según Enrollment.is_active).
        """
        course = self.get_object()
        enrolls = (Enrollment.objects
                   .select_related("student")
                   .filter(course=course, is_active=True)
                   .order_by("student__last_name", "student__first_name"))
        data = [{
            "enrollment_id": e.id,
            "student_id": e.student_id,
            "student_name": e.student.full_name,
            "rut": e.student.rut,
            "start_date": e.start_date,
        } for e in enrolls]
        return Response(data)

    @action(detail=True, methods=["get"], url_path="export-csv", permission_classes=[IsAcademicStaff])
    def export_csv(self, request, pk=None):
        """
        Exporta CSV del curso (matrícula activa).
        """
        course = self.get_object()
        enrolls = (Enrollment.objects
                   .select_related("student")
                   .filter(course=course, is_active=True)
                   .order_by("student__last_name", "student__first_name"))
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["enrollment_id", "student_id", "full_name", "rut", "start_date", "course", "period"])
        for e in enrolls:
            w.writerow([e.id, e.student_id, e.student.full_name, e.student.rut or "", e.start_date.isoformat(),
                        course.label, course.period.name])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="course_{course.id}_roster.csv"'
        return resp

    @action(detail=True, methods=["post"], url_path="enroll", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def enroll(self, request, pk=None):
        """
        Matricula a un estudiante en este curso.
        Body: { "student_id": <int>, "start_date": "YYYY-MM-DD" (opcional) }
        Regla: solo 1 matrícula activa por estudiante (se respeta la constraint).
        """
        course = self.get_object()
        sid = request.data.get("student_id")
        if not sid:
            raise ValidationError("Debe indicar 'student_id'.")
        try:
            student = Student.objects.get(pk=int(sid))
        except Exception:
            raise ValidationError("Estudiante no encontrado.")

        # ¿Ya tiene matrícula activa?
        active = Enrollment.objects.filter(student=student, is_active=True).first()
        if active:
            raise ValidationError("El estudiante ya posee una matrícula activa. Use 'transfer' para trasladar.")

        start_date = request.data.get("start_date") or now().date()
        enr = Enrollment.objects.create(
            student=student,
            course=course,
            start_date=start_date,
            is_active=True,
        )
        return Response({
            "ok": True,
            "enrollment_id": enr.id,
            "student_id": student.id,
            "course_id": course.id,
        }, status=201)

    @action(detail=True, methods=["post"], url_path="end-enrollment", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def end_enrollment(self, request, pk=None):
        """
        Finaliza la matrícula activa de un estudiante en este curso.
        Body: { "student_id": <int>, "end_date": "YYYY-MM-DD" (opcional=hoy) }
        """
        course = self.get_object()
        sid = request.data.get("student_id")
        if not sid:
            raise ValidationError("Debe indicar 'student_id'.")
        end_date = request.data.get("end_date")
        if end_date:
            try:
                end_date = timezone.datetime.fromisoformat(end_date).date()
            except Exception:
                raise ValidationError("Formato de 'end_date' inválido. Use YYYY-MM-DD.")
        else:
            end_date = now().date()

        enr = Enrollment.objects.filter(student_id=sid, course=course, is_active=True).first()
        if not enr:
            raise ValidationError("No existe matrícula activa de ese estudiante en este curso.")
        if end_date < enr.start_date:
            raise ValidationError("La fecha de término no puede ser anterior al inicio.")

        enr.end_date = end_date
        enr.is_active = False
        enr.save(update_fields=["end_date", "is_active"])
        return Response({"ok": True, "enrollment_id": enr.id})

    @action(detail=True, methods=["post"], url_path="transfer", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def transfer(self, request, pk=None):
        """
        Traslada la matrícula activa de un estudiante a otro curso.
        Body: { "student_id": <int>, "to_course_id": <int>, "date": "YYYY-MM-DD" (opcional=hoy) }
        """
        from_course = self.get_object()
        sid = request.data.get("student_id")
        to_course_id = request.data.get("to_course_id")
        date_str = request.data.get("date")
        if not sid or not to_course_id:
            raise ValidationError("Debe indicar 'student_id' y 'to_course_id'.")

        try:
            to_course = Course.objects.get(pk=int(to_course_id))
        except Exception:
            raise ValidationError("Curso destino no encontrado.")

        date_val = now().date()
        if date_str:
            try:
                date_val = timezone.datetime.fromisoformat(date_str).date()
            except Exception:
                raise ValidationError("Formato de 'date' inválido. Use YYYY-MM-DD.")

        enr = Enrollment.objects.filter(student_id=sid, course=from_course, is_active=True).first()
        if not enr:
            raise ValidationError("El estudiante no tiene matrícula activa en este curso.")

        if date_val < enr.start_date:
            raise ValidationError("La fecha de traslado no puede ser anterior al inicio de la matrícula.")

        # Cerrar matrícula origen y abrir en destino
        enr.end_date = date_val
        enr.is_active = False
        enr.save(update_fields=["end_date", "is_active"])

        # Impedir más de una activa
        existing_active = Enrollment.objects.filter(student_id=sid, is_active=True).exists()
        if existing_active:
            raise ValidationError("El estudiante ya posee otra matrícula activa; revise datos.")

        new_enr = Enrollment.objects.create(
            student_id=sid,
            course=to_course,
            start_date=date_val,
            is_active=True,
        )

        return Response({"ok": True, "from_enrollment_id": enr.id, "to_enrollment_id": new_enr.id})


# =====================================================
# Asignaturas por Curso
# =====================================================
class CourseSubjectViewSet(SmartModelViewSet):
    queryset = (
        CourseSubject.objects
        .select_related("course", "course__period", "subject", "teacher")
        .all()
    )
    serializer_class = CourseSubjectReadSerializer
    serializer_action_classes = {
        "create": CourseSubjectWriteSerializer,
        "update": CourseSubjectWriteSerializer,
        "partial_update": CourseSubjectWriteSerializer,
        "bulk_upsert": CourseSubjectWriteSerializer,
    }
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("course__section", "subject__name", "subject__code", "course__period__name")
    ordering_fields = ("course__period__start_date", "course__grade", "course__section",
                       "subject__name", "weekly_hours", "active")
    ordering = ("course__period__start_date", "course__grade", "course__section", "subject__name")

    def perform_create(self, serializer):
        course = serializer.validated_data.get("course")
        if not course.is_active:
            raise ValidationError("El curso está inactivo.")
        serializer.save()

    def perform_update(self, serializer):
        course = serializer.validated_data.get("course", serializer.instance.course)
        if not course.is_active:
            raise ValidationError("No se puede editar una asignatura de un curso inactivo.")
        serializer.save()

    @action(detail=False, methods=["post"], url_path="bulk-upsert", permission_classes=[IsAcademicStaff])
    def bulk_upsert(self, request):
        """Carga o actualiza múltiples CourseSubject en lote."""
        if not isinstance(request.data, list) or not request.data:
            raise ValidationError("Debe enviar una lista de items para bulk-upsert.")

        created_or_updated = []
        errors = []
        with transaction.atomic():
            for idx, payload in enumerate(request.data):
                s = CourseSubjectWriteSerializer(data=payload)
                if not s.is_valid():
                    errors.append({"index": idx, "errors": s.errors})
                    continue
                vd = s.validated_data
                course, subject = vd["course"], vd["subject"]
                cs, created = CourseSubject.objects.get_or_create(
                    course=course, subject=subject,
                    defaults={
                        "weekly_hours": vd.get("weekly_hours", 2),
                        "is_elective": vd.get("is_elective", False),
                        "active": vd.get("active", True),
                    }
                )
                if not created:
                    changed = False
                    for field in ("weekly_hours", "is_elective", "active"):
                        if field in vd and getattr(cs, field) != vd[field]:
                            setattr(cs, field, vd[field])
                            changed = True
                    if changed:
                        cs.full_clean()
                        cs.save()
                created_or_updated.append(cs.id)

        status_code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response({"ok_ids": created_or_updated, "errors": errors}, status=status_code)

    @action(detail=True, methods=["post"], url_path="assign-teacher", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def assign_teacher(self, request, pk=None):
        """
        Asigna un docente al CourseSubject.
        Body: { "teacher_id": <int> }
        """
        cs = self.get_object()
        tid = request.data.get("teacher_id")
        if not tid:
            raise ValidationError("Debe indicar 'teacher_id'.")
        # Evita import circular: AUTH_USER_MODEL es usuarios.User
        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            teacher = User.objects.get(pk=int(tid))
        except Exception:
            raise ValidationError("Docente no encontrado.")

        cs.teacher = teacher
        cs.save(update_fields=["teacher"])
        return Response({"ok": True, "course_subject_id": cs.id, "teacher_id": teacher.id})

    @action(detail=True, methods=["post"], url_path="clear-teacher", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def clear_teacher(self, request, pk=None):
        """
        Elimina la asignación directa de docente en CourseSubject (deja null).
        """
        cs = self.get_object()
        cs.teacher = None
        cs.save(update_fields=["teacher"])
        return Response({"ok": True})

    @action(detail=False, methods=["get"], url_path="export-csv", permission_classes=[IsAcademicStaff])
    def export_csv(self, request):
        """
        Exporta CSV de CourseSubjects (filtrados por los query params del list).
        """
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "period", "course", "subject_code", "subject_name", "teacher", "weekly_hours", "elective", "active"])
        for cs in qs:
            w.writerow([
                cs.id, cs.course.period.name, cs.course.label,
                cs.subject.code, cs.subject.name,
                (cs.teacher.get_full_name() or cs.teacher.username) if cs.teacher_id else "",
                cs.weekly_hours, "yes" if cs.is_elective else "no", "yes" if cs.active else "no"
            ])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="course_subjects.csv"'
        return resp


# =====================================================
# Asignaciones Docentes
# =====================================================
class TeacherAssignmentViewSet(SmartModelViewSet):
    queryset = (
        TeacherAssignment.objects
        .select_related("course_subject", "course_subject__course", "course_subject__subject", "teacher")
        .all()
    )
    serializer_class = TeacherAssignmentSerializer
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("teacher__username", "teacher__first_name", "teacher__last_name",
                     "course_subject__course__section", "course_subject__subject__name")
    ordering_fields = ("start_date", "end_date", "role")
    ordering = ("-start_date",)

    def get_queryset(self):
        qs = super().get_queryset()
        teacher = self.request.query_params.get("teacher")
        cs = self.request.query_params.get("course_subject")
        active = self._bool(self.request.query_params.get("active"))
        if teacher:
            qs = qs.filter(teacher_id=teacher) if str(teacher).isdigit() else qs
        if cs:
            qs = qs.filter(course_subject_id=cs) if str(cs).isdigit() else qs
        if active:
            today = now().date()
            qs = qs.filter(start_date__lte=today).filter(
                models.Q(end_date__isnull=True) | models.Q(end_date__gte=today)
            )
        return qs

    @action(detail=True, methods=["post"], url_path="end", permission_classes=[IsAcademicStaff])
    @transaction.atomic
    def end_assignment(self, request, pk=None):
        """
        Termina una asignación docente.
        Body: { "end_date": "YYYY-MM-DD" (opcional=hoy) }
        """
        ta = self.get_object()
        end_date = request.data.get("end_date")
        if end_date:
            try:
                end_date = timezone.datetime.fromisoformat(end_date).date()
            except Exception:
                raise ValidationError("Formato de 'end_date' inválido. Use YYYY-MM-DD.")
        else:
            end_date = now().date()

        if end_date < ta.start_date:
            raise ValidationError("La fecha de término no puede ser anterior al inicio.")

        ta.end_date = end_date
        ta.save(update_fields=["end_date"])
        return Response({"ok": True, "id": ta.id, "end_date": end_date.isoformat()})


# =====================================================
# Calendario Académico
# =====================================================
class AcademicCalendarEventViewSet(SmartModelViewSet):
    queryset = AcademicCalendarEvent.objects.select_related("period").all()
    serializer_class = AcademicCalendarEventSerializer
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("title", "location", "period__name")
    ordering_fields = ("start", "end", "event_type")
    ordering = ("start",)

    def get_queryset(self):
        qs = super().get_queryset()
        period = self.request.query_params.get("period")
        etype = self.request.query_params.get("type")
        if period:
            qs = qs.filter(period_id=period) if str(period).isdigit() else qs.filter(period__name=period)
        if etype:
            qs = qs.filter(event_type=etype)
        return qs

    @action(detail=False, methods=["get"], url_path="between")
    def between(self, request):
        """
        Lista eventos entre start y end (ISO8601).
        /calendar-events/between/?start=...&end=...&period=optional
        """
        start = request.query_params.get("start")
        end = request.query_params.get("end")
        if not start or not end:
            raise ValidationError("Debe indicar 'start' y 'end'.")
        try:
            start_dt = timezone.datetime.fromisoformat(start)
            end_dt = timezone.datetime.fromisoformat(end)
        except Exception:
            raise ValidationError("Formato de fecha inválido. Use ISO 8601.")
        if end_dt < start_dt:
            raise ValidationError("'end' no puede ser anterior a 'start'.")

        qs = self.get_queryset().filter(start__lt=end_dt, end__gt=start_dt).order_by("start")
        page = self.paginate_queryset(qs)
        ser = self.get_serializer(page or qs, many=True)
        return self.get_paginated_response(ser.data) if page is not None else Response(ser.data)

# =====================================================
# Estudiantes
# =====================================================

from .permissions import IsGuardianOrStaff, IsTeacherOrAcademicStaff


class StudentViewSet(SmartModelViewSet):
    """
    Gestión de estudiantes.
    - Apoderados ven solo sus hijos.
    - Docentes, UTP, Dirección y Staff ven todos.
    - Solo Staff / UTP / Dirección pueden editar.
    """
    queryset = Student.objects.prefetch_related("guardians").all()
    serializer_class = StudentSerializer
    permission_classes = [IsGuardianOrStaff]
    search_fields = ("first_name", "last_name", "middle_name", "rut", "email")
    ordering_fields = ("last_name", "first_name", "is_active", "created_at")
    ordering = ("last_name", "first_name")

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()

        # Apoderado: solo sus hijos
        if getattr(user, "is_guardian", False):
            qs = qs.filter(guardians=user)

        # Docente o personal académico: acceso completo
        return qs.distinct()

    @action(detail=False, methods=["get"], url_path="suggest")
    def suggest(self, request):
        """
        Búsqueda rápida de estudiantes (autocompletado).
        ?q=<texto>&limit=10
        """
        q = (request.query_params.get("q") or "").strip()
        limit = int(request.query_params.get("limit") or 10)
        qs = self.get_queryset()
        if q:
            qs = qs.filter(
                models.Q(first_name__icontains=q)
                | models.Q(last_name__icontains=q)
                | models.Q(rut__icontains=q)
            )
        qs = qs[:max(1, min(limit, 50))]
        data = [{"id": s.id, "label": s.full_name, "rut": s.rut} for s in qs]
        return Response(data)

    @action(detail=False, methods=["get"], url_path="export-csv", permission_classes=[IsTeacherOrAcademicStaff])
    def export_csv(self, request):
        """
        Exporta listado de estudiantes (según filtros activos).
        Solo disponible para personal académico o docentes.
        """
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "full_name", "rut", "email", "phone", "active"])
        for s in qs:
            w.writerow([s.id, s.full_name, s.rut or "", s.email or "", s.phone or "", s.is_active])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="students.csv"'
        return resp


# =====================================================
# Matrículas (Enrollments)
# =====================================================

class EnrollmentViewSet(SmartModelViewSet):
    """
    Gestión de matrículas (Enrollment).
    - Apoderados: ven matrículas de sus hijos.
    - Docentes: ven matrículas de sus cursos.
    - Staff / UTP / Dirección: control completo.
    """
    queryset = (
        Enrollment.objects
        .select_related("student", "course", "course__period")
        .all()
    )
    serializer_class = EnrollmentSerializer
    permission_classes = [IsGuardianOrStaff | IsTeacherOrAcademicStaff]
    search_fields = ("student__first_name", "student__last_name", "student__rut", "course__section")
    ordering_fields = ("start_date", "end_date", "is_active", "created_at")
    ordering = ("-start_date",)

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()

        # Apoderado: solo hijos
        if getattr(user, "is_guardian", False):
            qs = qs.filter(student__guardians=user)

        # Docente: matrículas de cursos donde enseña o es jefe
        elif getattr(user, "is_teacher", False):
            qs = qs.filter(
                models.Q(course__homeroom_teacher=user)
                | models.Q(course__course_subjects__teacher=user)
            )

        # Staff / UTP / Dirección: sin filtro
        return qs.distinct()

    @action(detail=False, methods=["get"], url_path="active")
    def active_enrollments(self, request):
        """
        Devuelve todas las matrículas activas visibles al usuario.
        """
        qs = self.get_queryset().filter(is_active=True)
        page = self.paginate_queryset(qs)
        ser = self.get_serializer(page or qs, many=True)
        return self.get_paginated_response(ser.data) if page else Response(ser.data)

    @action(detail=True, methods=["post"], url_path="end", permission_classes=[IsTeacherOrAcademicStaff])
    @transaction.atomic
    def end(self, request, pk=None):
        """
        Finaliza una matrícula individual.
        Body: { "end_date": "YYYY-MM-DD" (opcional=hoy) }
        Solo disponible para personal académico o docentes autorizados.
        """
        enr = self.get_object()
        end_date = request.data.get("end_date")
        if end_date:
            try:
                end_date = timezone.datetime.fromisoformat(end_date).date()
            except Exception:
                raise ValidationError("Formato de fecha inválido. Use YYYY-MM-DD.")
        else:
            end_date = now().date()

        if end_date < enr.start_date:
            raise ValidationError("La fecha de fin no puede ser anterior al inicio.")

        enr.end_date = end_date
        enr.is_active = False
        enr.save(update_fields=["end_date", "is_active"])
        return Response({"ok": True, "id": enr.id, "end_date": end_date.isoformat()})
