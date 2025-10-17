from __future__ import annotations

from django.http import HttpResponse
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from .choices import (
    AttendanceMark,
)
from .filters import (
    AttendanceFilter,
    ClosureFilter,
    CommunicationFilter,
    ObjectiveFilter,
    PlanFilter,
    ReferralFilter,
    ReviewFilter,
    SessionFilter,
)
from .models import (
    ClosureReport,
    GuardianCommunication,
    PDADocument,
    PlanObjective,
    ProgressReview,
    Referral,
    Session,
    SessionAttendance,
    SupportPlan,
)
from .permissions import (
    CanManagePDA,
    IsAuthenticatedAndActive,
)
from .serializers import (
    ClosureReportSerializer,
    GuardianCommunicationSerializer,
    IntakeAssessmentSerializer,
    PDADocumentSerializer,
    PlanObjectiveReadSerializer,
    PlanObjectiveWriteSerializer,
    ProgressReviewSerializer,
    ReferralReadSerializer,
    ReferralWriteSerializer,
    SessionAttendanceSerializer,
    SessionReadSerializer,
    SessionWriteSerializer,
    SupportPlanReadSerializer,
    SupportPlanWriteSerializer,
)
from .services import (  # intake; plans; sessions; exports; KPIs
    add_objective,
    bulk_set_attendance,
    cancel_session,
    export_plan_summary_txt,
    export_sessions_csv,
    plan_kpis,
    record_intake,
    referral_kpis,
    reschedule_session,
    set_attendance,
    student_kpis,
    update_plan_status,
    update_referral_status,
)


# ======================================================
# Referral (Derivaciones)
# ======================================================
class ReferralViewSet(viewsets.ModelViewSet):
    queryset = Referral.objects.select_related("student", "course", "referred_by", "co_referred_by")
    filterset_class = ReferralFilter
    search_fields = ("description", "student__first_name", "student__last_name")
    ordering_fields = ("referred_at", "priority", "status")
    permission_classes = [IsAuthenticatedAndActive]

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ReferralWriteSerializer
        return ReferralReadSerializer

    def get_permissions(self):
        # Crear derivación: cualquier usuario autenticado (típicamente docente/UTP)
        if self.action in {"create"}:
            return [IsAuthenticatedAndActive()]
        # Modificaciones “fuertes” (delete): sólo managers
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        """
        POST /pda/referrals/{id}/status/ { "status": "ACC|REJ|CXL|..." }
        """
        ref = self.get_object()
        new_status = (request.data.get("status") or "").strip()
        if not new_status:
            raise ValidationError({"status": _("Campo requerido")})
        ref = update_referral_status(referral=ref, new_status=new_status)
        return Response(ReferralReadSerializer(ref, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="intake")
    def intake(self, request, pk=None):
        """
        Crear/actualizar evaluación inicial (OneToOne).
        """
        ref = self.get_object()
        s = IntakeAssessmentSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        data = s.validated_data
        ia = record_intake(
            referral=ref,
            assessed_by=data.get("assessed_by") or request.user,
            screening_date=data.get("screening_date"),
            instruments=data.get("instruments"),
            findings=data.get("findings", ""),
            agreements=data.get("agreements", ""),
            consent_status=data.get("consent_status"),
            consent_document=data.get("consent_document"),
            consent_guardian_name=data.get("consent_guardian_name", ""),
        )
        return Response(IntakeAssessmentSerializer(ia, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="kpis")
    def kpis(self, request, pk=None):
        ref = self.get_object()
        return Response(referral_kpis(ref))


# ======================================================
# SupportPlan (PIA)
# ======================================================
class SupportPlanViewSet(viewsets.ModelViewSet):
    queryset = SupportPlan.objects.select_related("referral", "referral__student", "owner").prefetch_related("objectives")
    filterset_class = PlanFilter
    search_fields = ("notes",)
    ordering_fields = ("status", "start_date", "end_date", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SupportPlanWriteSerializer
        return SupportPlanReadSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        plan = self.get_object()
        new_status = (request.data.get("status") or "").strip()
        plan = update_plan_status(plan=plan, new_status=new_status)
        return Response(SupportPlanReadSerializer(plan, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="objectives/add")
    def objectives_add(self, request, pk=None):
        plan = self.get_object()
        s = PlanObjectiveWriteSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        obj = add_objective(plan=plan, **s.validated_data, )
        return Response(PlanObjectiveReadSerializer(obj, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="export/summary")
    def export_summary(self, request, pk=None):
        plan = self.get_object()
        txt = export_plan_summary_txt(plan)
        resp = HttpResponse(txt, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="plan_{plan.id}_resumen.txt"'
        return resp

    @action(detail=True, methods=["get"], url_path="kpis")
    def kpis(self, request, pk=None):
        plan = self.get_object()
        return Response(plan_kpis(plan))


# ======================================================
# PlanObjective
# ======================================================
class PlanObjectiveViewSet(viewsets.ModelViewSet):
    queryset = PlanObjective.objects.select_related("plan", "teacher", "plan__referral", "plan__referral__student")
    filterset_class = ObjectiveFilter
    search_fields = ("title", "description", "subject")
    ordering_fields = ("status", "domain", "due_date", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return PlanObjectiveWriteSerializer
        return PlanObjectiveReadSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]


# ======================================================
# Sessions (agenda) + asistencia y export
# ======================================================
class SessionViewSet(viewsets.ModelViewSet):
    queryset = Session.objects.select_related(
        "referral", "referral__student", "plan", "professional", "co_professional", "room"
    ).prefetch_related("objectives", "attendances")
    filterset_class = SessionFilter
    search_fields = ("notes", "materials", "homework")
    ordering_fields = ("start", "end", "status", "type", "created_at")
    permission_classes = [IsAuthenticatedAndActive]

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SessionWriteSerializer
        return SessionReadSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        if self.action in {"create"}:
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]

    @action(detail=False, methods=["get"], url_path="export/csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        csv_text = export_sessions_csv(qs)
        resp = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="pda_sessions.csv"'
        return resp

    @action(detail=True, methods=["post"], url_path="reschedule")
    def reschedule(self, request, pk=None):
        ses = self.get_object()
        start = request.data.get("start")
        end = request.data.get("end")
        if not start or not end:
            raise ValidationError({"start/end": _("Campos requeridos")})
        from rest_framework import serializers as drfs
        f = drfs.DateTimeField()
        start = f.run_validation(start); end = f.run_validation(end)
        room = request.data.get("room") or None
        professional = request.data.get("professional") or None
        typ = request.data.get("type") or None
        if room is not None and not str(room).isdigit():
            raise ValidationError({"room": _("ID inválido")})
        if professional is not None and not str(professional).isdigit():
            raise ValidationError({"professional": _("ID inválido")})
        # Cargar instancias si vinieron IDs
        if room is not None:
            from salas.models import Room
            room = Room.objects.get(pk=int(room))
        if professional is not None:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            professional = User.objects.get(pk=int(professional))
        ses = reschedule_session(session=ses, start=start, end=end, room=room, professional=professional, session_type=typ)
        return Response(SessionReadSerializer(ses, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        ses = self.get_object()
        reason = (request.data.get("reason") or "").strip()
        ses = cancel_session(session=ses, reason=reason)
        return Response(SessionReadSerializer(ses, context={"request": request}).data)

    # -------- Asistencia --------
    @action(detail=True, methods=["post"], url_path="attendance")
    def attendance(self, request, pk=None):
        """
        POST { "student": <id>, "mark": "P|L|E|A", "notes": "" }
        """
        ses = self.get_object()
        student_id = request.data.get("student")
        mark = request.data.get("mark") or AttendanceMark.PRESENT
        notes = request.data.get("notes", "")
        if not (student_id and str(student_id).isdigit()):
            raise ValidationError({"student": _("ID requerido")})
        from academico.models import Student
        stu = Student.objects.get(pk=int(student_id))
        att = set_attendance(session=ses, student=stu, mark=mark, notes=notes, recorded_by=request.user)
        return Response(SessionAttendanceSerializer(att, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="attendance/bulk")
    def attendance_bulk(self, request, pk=None):
        """
        POST [{ "student": <id>, "mark": "P|L|E|A", "notes": "" }, ...]
        """
        ses = self.get_object()
        items = []
        from academico.models import Student
        for it in (request.data or []):
            sid = it.get("student")
            if sid and str(sid).isdigit():
                items.append({
                    "student": Student.objects.get(pk=int(sid)),
                    "mark": it.get("mark", AttendanceMark.PRESENT),
                    "notes": it.get("notes", ""),
                })
        n = bulk_set_attendance(session=ses, items=items, recorded_by=request.user)
        return Response({"count": n}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="kpis")
    def kpis(self, request, pk=None):
        ses = self.get_object()
        # KPI de sesión podría incluir próximos pasos; por ahora devolvemos duración + conteo asistencias
        data = {
            "session_id": ses.id,
            "duration_minutes": ses.duration_minutes,
            "attendances": ses.attendances.count(),
            "present": ses.attendances.filter(mark__in=("P", "L", "E")).count(),
            "absent": ses.attendances.filter(mark="A").count(),
        }
        return Response(data)


# ======================================================
# Attendance (solo lectura; escritura via acciones de sesión)
# ======================================================
class AttendanceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SessionAttendance.objects.select_related("session", "student")
    filterset_class = AttendanceFilter
    serializer_class = SessionAttendanceSerializer
    permission_classes = [IsAuthenticatedAndActive]
    search_fields = ("notes",)
    ordering_fields = ("created_at",)


# ======================================================
# Comunicaciones / Revisiones / Cierre
# ======================================================
class CommunicationViewSet(viewsets.ModelViewSet):
    queryset = GuardianCommunication.objects.select_related("referral", "plan", "by")
    filterset_class = CommunicationFilter
    serializer_class = GuardianCommunicationSerializer
    permission_classes = [IsAuthenticatedAndActive]
    ordering_fields = ("communication_at",)

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]


class ReviewViewSet(viewsets.ModelViewSet):
    queryset = ProgressReview.objects.select_related("plan")
    filterset_class = ReviewFilter
    serializer_class = ProgressReviewSerializer
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]


class ClosureViewSet(viewsets.ModelViewSet):
    queryset = ClosureReport.objects.select_related("plan", "plan__referral", "plan__referral__student")
    filterset_class = ClosureFilter
    serializer_class = ClosureReportSerializer
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]


# ======================================================
# Documentos (adjuntos genéricos)
# ======================================================
class PDADocumentViewSet(viewsets.ModelViewSet):
    queryset = PDADocument.objects.select_related("content_type", "uploaded_by")
    serializer_class = PDADocumentSerializer
    permission_classes = [IsAuthenticatedAndActive]
    parser_classes = (MultiPartParser, FormParser)
    search_fields = ("title", "notes")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE", "POST"):
            return [IsAuthenticatedAndActive(), CanManagePDA()]
        return [IsAuthenticatedAndActive()]


# ======================================================
# KPIs por estudiante (endpoint auxiliar)
# ======================================================
class KPIViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticatedAndActive]

    @action(detail=False, methods=["get"], url_path="student")
    def by_student(self, request):
        student_id = request.query_params.get("student")
        if not (student_id and str(student_id).isdigit()):
            raise ValidationError({"student": _("Parámetro requerido")})
        data = student_kpis(int(student_id))
        return Response(data)
