from __future__ import annotations

import csv
import io

import openpyxl
from django.db import transaction
from django.http import HttpResponse
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from .models import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceService,
    AttendanceSession,
    AttendanceStatus,
)
from .models_summary import AttendanceSummary
from .serializers import (
    AttendanceJustificationReadSerializer,
    AttendanceJustificationWriteSerializer,
    AttendanceRecordBulkResultSerializer,
    AttendanceRecordExportSerializer,
    AttendanceRecordItemSerializer,
    AttendanceRecordReadSerializer,
    AttendanceRecordWriteSerializer,
    AttendanceSessionReadSerializer,
    AttendanceSessionWriteSerializer,
    AttendanceSummarySerializer,
)

# =====================================================
# Import de permisos centralizados
# =====================================================
from .services.permissions import (
    can_user_close_session,
    can_user_edit_record,
    can_user_edit_session,
)


# =====================================================
# Permisos generales
# =====================================================
class IsReaderAnyoneWriterAdminOrTeacher(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        user = request.user
        if user and user.is_staff:
            return True
        if isinstance(obj, AttendanceSession):
            return can_user_edit_session(user, obj)
        if isinstance(obj, AttendanceRecord):
            return can_user_edit_record(user, obj)
        if isinstance(obj, AttendanceJustification):
            return request.method in ("POST",) or user.is_staff
        return False


# =====================================================
# Base ViewSet flexible
# =====================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, type] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(v: str | None):
        if v is None:
            return None
        return v.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# =====================================================
# Sesión de asistencia
# =====================================================
class AttendanceSessionViewSet(SmartModelViewSet):
    queryset = (
        AttendanceSession.objects
        .select_related("period", "course_subject", "course_subject__course",
                        "course_subject__subject", "taken_by")
        .all()
    )
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = AttendanceSessionReadSerializer
    serializer_action_classes = {
        "create": AttendanceSessionWriteSerializer,
        "update": AttendanceSessionWriteSerializer,
        "partial_update": AttendanceSessionWriteSerializer,
    }
    search_fields = ("course_subject__course__section", "course_subject__subject__name", "block_code", "notes")
    ordering_fields = ("date", "course_subject__course__grade", "course_subject__course__section", "is_closed")
    ordering = ("-date",)

    def get_queryset(self):
        qs = super().get_queryset()
        period = self.request.query_params.get("period")
        course_subject = self.request.query_params.get("course_subject")
        date = self.request.query_params.get("date")
        closed = self._bool(self.request.query_params.get("closed"))

        if period:
            qs = qs.filter(period_id=period) if period.isdigit() else qs.filter(period__name=period)
        if course_subject:
            qs = qs.filter(course_subject_id=course_subject)
        if date:
            qs = qs.filter(date=date)
        if closed is not None:
            qs = qs.filter(is_closed=closed)
        return qs

    def perform_create(self, serializer):
        obj = serializer.save()
        if not can_user_edit_session(self.request.user, obj):
            raise PermissionDenied("No tiene permiso para crear esta sesión.")
        if not obj.taken_by_id:
            obj.taken_by = self.request.user if self.request.user.is_authenticated else None
            obj.save(update_fields=["taken_by"])

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        session = self.get_object()
        if not can_user_close_session(request.user, session):
            raise PermissionDenied("No tiene permiso para cerrar esta sesión.")
        if session.is_closed:
            return Response({"detail": "La sesión ya está cerrada."}, status=status.HTTP_200_OK)
        AttendanceService.close_session(session, request.user)
        return Response({"status": "closed", "closed_at": session.closed_at})

    @action(detail=True, methods=["get"], url_path="records")
    def records(self, request, pk=None):
        session = self.get_object()
        qs = (
            AttendanceRecord.objects
            .select_related("justification")
            .filter(session=session)
            .order_by("student_id")
        )
        ser = AttendanceRecordReadSerializer(qs, many=True)
        return Response(ser.data)


# =====================================================
# Registro de asistencia
# =====================================================
class AttendanceRecordViewSet(SmartModelViewSet):
    queryset = (
        AttendanceRecord.objects
        .select_related("session", "justification",
                        "session__course_subject", "session__course_subject__course",
                        "session__course_subject__subject")
        .all()
    )
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = AttendanceRecordReadSerializer
    serializer_action_classes = {
        "create": AttendanceRecordWriteSerializer,
        "update": AttendanceRecordWriteSerializer,
        "partial_update": AttendanceRecordWriteSerializer,
        "bulk_upsert": AttendanceRecordItemSerializer,
        "apply_justification": AttendanceRecordWriteSerializer,
    }
    search_fields = ("notes",)
    ordering_fields = ("status", "student", "created_at", "updated_at")
    ordering = ("student",)

    def get_queryset(self):
        qs = super().get_queryset()
        session = self.request.query_params.get("session")
        student = self.request.query_params.get("student")
        status_q = self.request.query_params.get("status")
        if session:
            qs = qs.filter(session_id=session)
        if student:
            qs = qs.filter(student_id=student)
        if status_q:
            qs = qs.filter(status=status_q)
        return qs

    def perform_create(self, serializer):
        session = serializer.validated_data.get("session")
        if not session:
            raise ValidationError("Debe indicar 'session'.")
        if session.is_closed:
            raise ValidationError("La sesión está cerrada; no se puede modificar.")
        if not can_user_edit_session(self.request.user, session):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.session.is_closed:
            raise ValidationError("La sesión está cerrada; no se puede modificar.")
        if not can_user_edit_record(self.request.user, instance):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")
        serializer.save()

    @action(detail=False, methods=["post"], url_path="bulk-upsert")
    def bulk_upsert(self, request):
        if not isinstance(request.data, list) or not request.data:
            raise ValidationError("Debe enviar una lista de registros.")
        first = request.data[0]
        first_ser = AttendanceRecordItemSerializer(data=first)
        first_ser.is_valid(raise_exception=True)
        session_id = first_ser.validated_data["session"]

        try:
            session = AttendanceSession.objects.select_related("course_subject").get(id=session_id)
        except AttendanceSession.DoesNotExist:
            raise NotFound("Sesión no encontrada.")
        if session.is_closed:
            raise ValidationError("La sesión está cerrada; no se puede modificar.")
        if not can_user_edit_session(request.user, session):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")

        ok_ids, errors = [], []
        with transaction.atomic():
            for idx, payload in enumerate(request.data):
                item = AttendanceRecordItemSerializer(data=payload)
                if not item.is_valid():
                    errors.append({"index": idx, "errors": item.errors})
                    continue
                vd = item.validated_data
                if vd["session"] != session_id:
                    errors.append({
                        "index": idx,
                        "errors": {"session": ["Todos los registros deben pertenecer a la misma sesión."]}
                    })
                    continue

                rec, created = AttendanceRecord.objects.get_or_create(
                    session_id=vd["session"],
                    student_id=vd["student"],
                    defaults={
                        "status": vd.get("status", AttendanceStatus.PRESENTE),
                        "minutes_late": vd.get("minutes_late", 0),
                        "justification_id": vd.get("justification"),
                        "notes": vd.get("notes", ""),
                    }
                )
                if not created:
                    changed = False
                    for field in ("status", "minutes_late", "justification_id", "notes"):
                        new_val = vd.get(field if field != "justification_id" else "justification")
                        if field == "justification_id":
                            new_val = vd.get("justification")
                        if new_val is not None and getattr(rec, field) != new_val:
                            setattr(rec, field, new_val)
                            changed = True
                    if changed:
                        rec.full_clean()
                        rec.save()
                ok_ids.append(rec.id)

        res = AttendanceRecordBulkResultSerializer({"ok_ids": ok_ids, "errors": errors})
        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response(res.data, status=code)

    @action(detail=True, methods=["post"], url_path="apply-justification")
    def apply_justification(self, request, pk=None):
        record = self.get_object()
        if record.session.is_closed:
            raise ValidationError("La sesión está cerrada; no se puede modificar.")
        if not can_user_edit_record(request.user, record):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")

        just_id = request.data.get("justification")
        if not just_id:
            raise ValidationError("Debe indicar 'justification'.")

        try:
            just = AttendanceJustification.objects.get(id=just_id)
        except AttendanceJustification.DoesNotExist:
            raise NotFound("Justificación no encontrada.")

        AttendanceService.apply_justification(record, just)
        return Response({"status": "applied", "record_id": record.id, "justification": just.id})

    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        ser = AttendanceRecordExportSerializer(qs, many=True)
        buf = csv.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "student_name", "course", "subject", "session", "status", "minutes_late", "notes", "created_at"])
        for row in ser.data:
            w.writerow([
                row["id"], row["student_name"], row["course_label"], row["subject_name"],
                row["session"], row["status"], row["minutes_late"], row["notes"], row["created_at"]
            ])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="attendance_records.csv"'
        return resp


# =====================================================
# Justificaciones
# =====================================================
class AttendanceJustificationViewSet(SmartModelViewSet):
    queryset = (
        AttendanceJustification.objects
        .select_related("session", "decided_by", "submitted_by")
        .all()
    )
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = AttendanceJustificationReadSerializer
    serializer_action_classes = {
        "create": AttendanceJustificationWriteSerializer,
        "update": AttendanceJustificationWriteSerializer,
        "partial_update": AttendanceJustificationWriteSerializer,
        "approve": AttendanceJustificationWriteSerializer,
        "reject": AttendanceJustificationWriteSerializer,
        "annul": AttendanceJustificationWriteSerializer,
    }
    search_fields = ("reason", "decision_notes")
    ordering_fields = ("status", "date", "created_at")
    ordering = ("-created_at",)

    def get_queryset(self):
        qs = super().get_queryset()
        student = self.request.query_params.get("student")
        status_q = self.request.query_params.get("status")
        date = self.request.query_params.get("date")
        if student:
            qs = qs.filter(student_id=student)
        if status_q:
            qs = qs.filter(status=status_q)
        if date:
            qs = qs.filter(date=date)
        return qs

    def perform_create(self, serializer):
        serializer.save(submitted_by=self.request.user if self.request.user.is_authenticated else None)

    def _require_staff(self, request):
        if not request.user.is_staff:
            raise PermissionDenied("Solo administradores pueden resolver justificaciones.")

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        self._require_staff(request)
        obj = self.get_object()
        notes = request.data.get("notes", "")
        obj.approve(by_user=request.user, notes=notes)
        return Response({"status": "approved", "id": obj.id, "decided_at": obj.decided_at})

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        self._require_staff(request)
        obj = self.get_object()
        notes = request.data.get("notes", "")
        obj.reject(by_user=request.user, notes=notes)
        return Response({"status": "rejected", "id": obj.id, "decided_at": obj.decided_at})

    @action(detail=True, methods=["post"], url_path="annul")
    def annul(self, request, pk=None):
        self._require_staff(request)
        obj = self.get_object()
        notes = request.data.get("notes", "")
        obj.annul(by_user=request.user, notes=notes)
        return Response({"status": "annulled", "id": obj.id, "decided_at": obj.decided_at})


# =====================================================
# Resúmenes de asistencia
# =====================================================
class AttendanceSummaryViewSet(SmartModelViewSet):
    queryset = (
        AttendanceSummary.objects
        .select_related("student", "course_subject", "course_subject__course",
                        "course_subject__subject", "period")
        .all()
    )
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = AttendanceSummarySerializer
    search_fields = ("student__first_name", "student__last_name", "course_subject__subject__name")
    ordering_fields = ("total", "presentes", "ausentes", "justificadas", "atrasos", "actualizado_en")
    ordering = ("-actualizado_en",)

    def get_queryset(self):
        qs = super().get_queryset()
        period = self.request.query_params.get("period")
        student = self.request.query_params.get("student")
        course_subject = self.request.query_params.get("course_subject")
        if period:
            qs = qs.filter(period_id=period)
        if student:
            qs = qs.filter(student_id=student)
        if course_subject:
            qs = qs.filter(course_subject_id=course_subject)
        return qs

    # --- Exportaciones ---
    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        ser = AttendanceSummarySerializer(qs, many=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Estudiante", "Curso", "Asignatura", "Período", "Total", "Presentes", "Ausentes", "Justificadas", "Atrasos", "Última actualización"])
        for s in ser.data:
            w.writerow([
                s["student_name"], s["course_label"], s["subject_name"], s["period_label"],
                s["total"], s["presentes"], s["ausentes"], s["justificadas"], s["atrasos"], s["actualizado_en"]
            ])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="attendance_summary.csv"'
        return resp

    @action(detail=False, methods=["get"], url_path="export-xlsx")
    def export_xlsx(self, request):
        qs = self.filter_queryset(self.get_queryset())
        ser = AttendanceSummarySerializer(qs, many=True)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Resumen Asistencia"
        headers = ["Estudiante", "Curso", "Asignatura", "Período", "Total", "Presentes", "Ausentes", "Justificadas", "Atrasos", "Última actualización"]
        ws.append(headers)
        for s in ser.data:
            ws.append([
                s["student_name"], s["course_label"], s["subject_name"], s["period_label"],
                s["total"], s["presentes"], s["ausentes"], s["justificadas"], s["atrasos"], s["actualizado_en"]
            ])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(buf.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = 'attachment; filename="attendance_summary.xlsx"'
        return resp
