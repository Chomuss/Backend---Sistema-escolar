from celery import shared_task
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from academico.models import AcademicRisk, Student
from asistencia.models import (
    AttendanceRecord,
    AttendanceService,
    AttendanceSession,
    AttendanceStatus,
)
from asistencia.models_summary import AttendanceSummary

User = get_user_model()


@shared_task(name="asistencia.tareas_automaticas")
def tareas_automaticas():
    """
    Tarea Celery que replica el comando `tareas_asistencia`.
    Se ejecuta diariamente para mantener el módulo sincronizado.
    """
    hoy = timezone.localdate()
    sistema, _ = User.objects.get_or_create(username="sistema", defaults={"is_active": False})

    resultados = {
        "cerradas": cerrar_sesiones_antiguas(sistema, hoy),
        "resumenes": recalcular_resumenes(),
        "riesgos": actualizar_riesgos(),
        "timestamp": f"{timezone.now():%Y-%m-%d %H:%M:%S}"
    }

    print(f"[CELERY] Mantenimiento completado: {resultados}")
    return resultados


# -------------------------------------------------
def cerrar_sesiones_antiguas(sistema, hoy):
    sesiones = AttendanceSession.objects.filter(is_closed=False, date__lt=hoy)
    count = sesiones.count()
    for s in sesiones:
        AttendanceService.close_session(s, by_user=sistema)
    return count


# -------------------------------------------------
def recalcular_resumenes():
    with transaction.atomic():
        AttendanceSummary.objects.all().delete()

        registros = AttendanceRecord.objects.select_related(
            "session__period", "session__course_subject", "student"
        )

        grouped = {}
        for rec in registros:
            key = (rec.student_id, rec.session.course_subject_id, rec.session.period_id)
            grouped.setdefault(key, []).append(rec)

        for (student_id, cs_id, period_id), records in grouped.items():
            total = len(records)
            presentes = sum(1 for r in records if r.status == AttendanceStatus.PRESENTE)
            ausentes = sum(1 for r in records if r.status == AttendanceStatus.AUSENTE)
            justificadas = sum(1 for r in records if r.status == AttendanceStatus.JUSTIFICADA)
            atrasos = sum(1 for r in records if r.status == AttendanceStatus.ATRASO)

            AttendanceSummary.objects.create(
                student_id=student_id,
                course_subject_id=cs_id,
                period_id=period_id,
                total=total,
                presentes=presentes,
                ausentes=ausentes,
                justificadas=justificadas,
                atrasos=atrasos,
                actualizado_en=timezone.now(),
            )
    return len(grouped)


# -------------------------------------------------
def actualizar_riesgos():
    total_actualizados = 0

    for student in Student.objects.all():
        resumenes = AttendanceSummary.objects.filter(student=student)
        if not resumenes.exists():
            continue

        total_asistencias = sum(r.total for r in resumenes)
        ausencias = sum(r.ausentes for r in resumenes)
        if total_asistencias == 0:
            continue

        porcentaje_ausencias = (ausencias / total_asistencias) * 100

        if porcentaje_ausencias >= 30:
            nivel = AcademicRisk.ALTO
        elif porcentaje_ausencias >= 15:
            nivel = AcademicRisk.MEDIO
        else:
            nivel = AcademicRisk.BAJO

        if student.risk_level != nivel:
            student.risk_level = nivel
            student.save(update_fields=["risk_level"])
            total_actualizados += 1

    return total_actualizados
