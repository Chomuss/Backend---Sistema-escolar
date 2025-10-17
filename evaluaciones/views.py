from __future__ import annotations

import csv
import logging
from io import StringIO

from django.db import models, transaction
from django.http import HttpResponse
from django.utils.timezone import now
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from .models import Evaluation, EvaluationGrade, PeriodClosure
from .permissions import (
    IsAdminOrReadOnly,
    IsOwnerOrTeacher,
    IsReaderAnyoneWriterAdminOrTeacher,
)
from .serializers import (
    EvaluationGradeBulkItemSerializer,
    EvaluationGradeBulkResultSerializer,
    EvaluationGradeReadSerializer,
    EvaluationGradeWriteSerializer,
    EvaluationReadSerializer,
    EvaluationWriteSerializer,
    PeriodClosureReadSerializer,
    PeriodClosureWriteSerializer,
)

logger = logging.getLogger(__name__)


# ======================================
# Helpers permisos: docente asignado
# ======================================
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


def user_can_write_evaluation(user, evaluation: Evaluation) -> bool:
    return user.is_staff or user_is_teacher_of_course_subject(user, evaluation.course_subject_id)


# ======================================
# Base con selección
# ======================================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, type] = {}
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(v: str | None):
        if v is None:
            return None
        return v.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ======================================
# Evaluaciones
# ======================================
class EvaluationViewSet(SmartModelViewSet):
    queryset = (Evaluation.objects
                .select_related("course_subject", "course_subject__course",
                                "course_subject__subject", "period")
                .all())
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = EvaluationReadSerializer
    serializer_action_classes = {
        "create": EvaluationWriteSerializer,
        "update": EvaluationWriteSerializer,
        "partial_update": EvaluationWriteSerializer,
    }
    search_fields = ("title", "notes", "course_subject__course__section",
                     "course_subject__subject__name", "period__name")
    ordering_fields = ("date", "weight", "is_published", "is_locked", "type")
    ordering = ("-date", "title")

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        cs = params.get("course_subject")
        period = params.get("period")
        if cs:
            qs = qs.filter(course_subject_id=cs)
        if period:
            qs = qs.filter(period_id=period) if str(period).isdigit() else qs.filter(period__name=period)
        if params.get("type"):
            qs = qs.filter(type=params["type"])
        if params.get("date_from"):
            qs = qs.filter(date__gte=params["date_from"])
        if params.get("date_to"):
            qs = qs.filter(date__lte=params["date_to"])
        if self._bool(params.get("published")) is not None:
            qs = qs.filter(is_published=self._bool(params["published"]))
        if self._bool(params.get("locked")) is not None:
            qs = qs.filter(is_locked=self._bool(params["locked"]))
        return qs

    def perform_create(self, serializer):
        obj = serializer.save()
        if not user_can_write_evaluation(self.request.user, obj):
            raise PermissionDenied("No tiene permiso para crear en este Curso–Asignatura.")
        logger.info(f"[EVALUATION] Creada evaluación '{obj.title}' por {self.request.user.username}")

    def perform_update(self, serializer):
        obj = self.get_object()
        if not user_can_write_evaluation(self.request.user, obj):
            raise PermissionDenied("No tiene permiso para editar esta evaluación.")
        serializer.save()
        logger.info(f"[EVALUATION] Actualizada evaluación '{obj.title}' por {self.request.user.username}")

    # -------- Acciones --------
    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.publish()
        logger.info(f"[EVALUATION] Publicada evaluación {ev.id} por {request.user.username}")
        return Response({"status": "published", "id": ev.id})

    @action(detail=True, methods=["post"], url_path="unpublish")
    def unpublish(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.unpublish()
        logger.info(f"[EVALUATION] Ocultada evaluación {ev.id} por {request.user.username}")
        return Response({"status": "unpublished", "id": ev.id})

    @action(detail=True, methods=["post"], url_path="lock")
    def lock(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.lock()
        logger.info(f"[EVALUATION] Bloqueada evaluación {ev.id} por {request.user.username}")
        return Response({"status": "locked", "id": ev.id})

    @action(detail=True, methods=["post"], url_path="unlock")
    def unlock(self, request, pk=None):
        ev = self.get_object()
        if not request.user.is_staff:
            raise PermissionDenied("Solo administradores pueden desbloquear.")
        ev.unlock()
        logger.info(f"[EVALUATION] Desbloqueada evaluación {ev.id} por {request.user.username}")
        return Response({"status": "unlocked", "id": ev.id})

    @action(detail=True, methods=["post"], url_path="recompute-avg")
    def recompute_avg(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para recalcular promedio.")
        ev.recompute_average_cache()
        return Response({"status": "recomputed", "avg_cache": str(ev.avg_cache)})

    @action(detail=False, methods=["get"], url_path="export-all")
    def export_all(self, request):
        cs = request.query_params.get("course_subject")
        if not cs:
            raise ValidationError("Debe indicar ?course_subject=ID")
        qs = self.get_queryset().filter(course_subject_id=cs)
        buffer = StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["evaluation_id", "title", "date", "weight", "avg_cache"])
        for e in qs:
            writer.writerow([e.id, e.title, e.date, e.weight, e.avg_cache])
        data = "\ufeff" + buffer.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="evaluaciones_curso_{cs}.csv"'
        return resp


# ======================================
# Modificación de pruebas
# ======================================
class EvaluationGradeViewSet(SmartModelViewSet):
    queryset = (EvaluationGrade.objects
                .select_related("evaluation", "evaluation__course_subject",
                                "evaluation__course_subject__course",
                                "evaluation__course_subject__subject")
                .all())
    permission_classes = [IsOwnerOrTeacher]
    serializer_class = EvaluationGradeReadSerializer
    serializer_action_classes = {
        "create": EvaluationGradeWriteSerializer,
        "update": EvaluationGradeWriteSerializer,
        "partial_update": EvaluationGradeWriteSerializer,
        "bulk_upsert": EvaluationGradeBulkItemSerializer,
    }
    search_fields = ("comment",)
    ordering_fields = ("student", "grade", "status", "created_at")
    ordering = ("student",)

    def _check_perms_for_eval(self, evaluation_id: int):
        try:
            ev = Evaluation.objects.get(id=evaluation_id)
        except Evaluation.DoesNotExist:
            raise NotFound("Evaluación no encontrada.")
        if ev.is_locked:
            raise ValidationError("La evaluación está bloqueada; no se puede modificar.")
        return ev

    @action(detail=False, methods=["post"], url_path="bulk-upsert")
    def bulk_upsert(self, request):
        if not isinstance(request.data, list) or not request.data:
            raise ValidationError("Debe enviar una lista de notas.")
        first_ser = EvaluationGradeBulkItemSerializer(data=request.data[0])
        first_ser.is_valid(raise_exception=True)
        ev = self._check_perms_for_eval(first_ser.validated_data["evaluation"])
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para modificar esta evaluación.")

        ok_ids, errors = [], []
        with transaction.atomic():
            for idx, payload in enumerate(request.data):
                s = EvaluationGradeBulkItemSerializer(data=payload)
                if not s.is_valid():
                    errors.append({"index": idx, "errors": s.errors})
                    continue
                vd = s.validated_data
                if vd["evaluation"] != ev.id:
                    errors.append({"index": idx, "errors": {"evaluation": ["Todos los ítems deben pertenecer a la misma evaluación."]}})
                    continue
                if not (1.0 <= float(vd["grade"]) <= 7.0):
                    errors.append({"index": idx, "errors": {"grade": ["Nota fuera de rango (1.0–7.0)."]}})
                    continue

                rec, created = EvaluationGrade.objects.get_or_create(
                    evaluation_id=vd["evaluation"],
                    student_id=vd["student"],
                    defaults={"grade": vd["grade"], "status": vd["status"], "comment": vd.get("comment", "")},
                )
                if not created:
                    changed = False
                    for field in ("grade", "status", "comment"):
                        new_val = vd.get(field)
                        if new_val is not None and getattr(rec, field) != new_val:
                            setattr(rec, field, new_val)
                            changed = True
                    if changed:
                        rec.full_clean()
                        rec.save()
                ok_ids.append(rec.id)

        ev.recompute_average_cache()
        logger.info(f"[GRADES] Carga masiva completada en evaluación {ev.id} por {request.user.username}")
        result = EvaluationGradeBulkResultSerializer({"ok_ids": ok_ids, "errors": errors})
        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response(result.data, status=code)


# ======================================
# Periodos de cierres
# ======================================
class PeriodClosureViewSet(SmartModelViewSet):
    queryset = (PeriodClosure.objects
                .select_related("course_subject", "course_subject__course",
                                "course_subject__subject", "period", "closed_by")
                .all())
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = PeriodClosureReadSerializer
    serializer_action_classes = {
        "create": PeriodClosureWriteSerializer,
        "update": PeriodClosureWriteSerializer,
        "partial_update": PeriodClosureWriteSerializer,
    }
    search_fields = ("notes", "period__name", "course_subject__subject__name")
    ordering_fields = ("is_closed", "closed_at", "created_at")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        obj = self.get_object()
        if not request.user.is_staff:
            raise PermissionDenied("Solo administradores pueden cerrar periodos.")
        if obj.is_closed:
            return Response({"detail": "El periodo ya está cerrado."}, status=status.HTTP_200_OK)
        obj.close(by_user=request.user, notes=request.data.get("notes", ""))
        logger.info(f"[PERIOD] Cerrado periodo {obj.id} por {request.user.username}")
        return Response({
            "status": "closed",
            "weights_sum_snapshot": str(obj.weights_sum_snapshot or "0.0"),
            "weights_exact_100": obj.weights_exact_100,
            "closed_at": obj.closed_at,
        })

    @action(detail=True, methods=["post"], url_path="reopen")
    def reopen(self, request, pk=None):
        obj = self.get_object()
        if not request.user.is_staff:
            raise PermissionDenied("Solo administradores pueden reabrir un cierre.")
        if not obj.is_closed:
            return Response({"detail": "El cierre ya está abierto."}, status=status.HTTP_200_OK)
        obj.reopen(by_user=request.user, notes=request.data.get("notes", ""))
        logger.info(f"[PERIOD] Reabierto periodo {obj.id} por {request.user.username}")
        return Response({"status": "reopened"})
