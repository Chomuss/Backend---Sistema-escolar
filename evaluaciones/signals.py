# apps/evaluaciones/signals.py
from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from academico.models import Student
from asistencia.models_summary import AttendanceSummary
from observaciones.models import Observation

from .models import Evaluation, EvaluationGrade


# ======================================================
# 1. Recalcular promedio de evaluación
# ======================================================
@receiver(post_save, sender=EvaluationGrade)
@receiver(post_delete, sender=EvaluationGrade)
def recompute_evaluation_average(sender, instance: EvaluationGrade, **kwargs):
    """
    Recalcula el promedio general de una evaluación al crear, actualizar o eliminar una nota.
    """
    ev: Evaluation = instance.evaluation
    try:
        with transaction.atomic():
            ev.recompute_average_cache()
    except Exception as e:
        print(f"[EVALUACIONES] Error recalculando promedio para {ev}: {e}")


# ======================================================
# 2. Generar observación por ausentismo académico
# ======================================================
@receiver(post_save, sender=EvaluationGrade)
def generar_alerta_por_asistencia(sender, instance: EvaluationGrade, **kwargs):
    """
    Genera una observación académica si el alumno presenta >20% de ausencias injustificadas
    en el curso correspondiente a la evaluación.
    Además, actualiza el nivel de riesgo académico del estudiante.
    """
    try:
        summary = AttendanceSummary.objects.get(
            student=instance.student,
            course_subject=instance.evaluation.course_subject,
            period=instance.evaluation.period,
        )
    except AttendanceSummary.DoesNotExist:
        return

    if summary.total == 0:
        return

    porcentaje_ausencias = (summary.ausentes / summary.total) * 100
    student: Student = instance.student

    # ------------------------------------------------------
    # 2.1 Generar observación si supera el 20% de ausencias
    # ------------------------------------------------------
    if porcentaje_ausencias >= 20:
        Observation.objects.create(
            student=student,
            category="ASISTENCIA",
            level="PREVENTIVA",
            description=(
                f"El estudiante presenta {porcentaje_ausencias:.1f}% de inasistencias injustificadas "
                f"en {instance.evaluation.course_subject.subject}. Requiere seguimiento académico."
            ),
            recorded_at=timezone.now(),
            created_by=instance.evaluation.teacher,
        )
        print(f"[OBSERVACIÓN] Alerta de asistencia generada para {student} ({porcentaje_ausencias:.1f}%).")

    # ------------------------------------------------------
    # 2.2 Actualizar nivel de riesgo académico
    # ------------------------------------------------------
    try:
        # Determinar nivel de riesgo
        if porcentaje_ausencias < 10:
            nivel = "BAJO"
        elif 10 <= porcentaje_ausencias < 20:
            nivel = "MEDIO"
        else:
            nivel = "ALTO"

        # Intentar actualizar el campo si existe
        if hasattr(student, "risk_level"):
            current = getattr(student, "risk_level", None)
            if current != nivel:
                student.risk_level = nivel
                student.save(update_fields=["risk_level"])
                print(f"[RIESGO] Nivel académico actualizado a '{nivel}' para {student}.")
        else:
            # Si el modelo no tiene el campo, solo mostrar alerta
            print(f"[RIESGO] {student} → nivel sugerido: {nivel} (no se guardó en modelo).")

    except Exception as e:
        print(f"[RIESGO] Error al actualizar nivel de riesgo para {student}: {e}")
