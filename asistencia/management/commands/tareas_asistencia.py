from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from services.attendance import AttendanceService

from asistencia.models import AttendanceRecord, AttendanceSession, AttendanceStatus
from asistencia.models_summary import AttendanceSummary

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Ejecuta las tareas automáticas del módulo de asistencia:\n"
        " - Cierra sesiones antiguas abiertas\n"
        " - Recalcula los resúmenes (AttendanceSummary)\n"
        " - Sincroniza niveles de riesgo académico"
    )

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        sistema, _ = User.objects.get_or_create(
            username="sistema", defaults={"is_active": False}
        )

        self.stdout.write(
            self.style.NOTICE(f"Iniciando mantenimiento de asistencia — {timezone.now():%Y-%m-%d %H:%M}")
        )

        cerradas = self.cerrar_sesiones_antiguas(sistema, hoy)
        recalculadas = self.recalcular_resumenes()
        riesgos = self.actualizar_riesgos()

        self.stdout.write(
            self.style.SUCCESS(
                f"✅ Mantenimiento completado: "
                f"{cerradas} sesiones cerradas, {recalculadas} resúmenes recalculados, "
                f"{riesgos} estudiantes actualizados con nivel de riesgo."
            )
        )

    # -------------------------------------------------
    def cerrar_sesiones_antiguas(self, sistema, hoy):
        """
        Cierra automáticamente las sesiones de fechas anteriores a hoy.
        """
        sesiones = AttendanceSession.objects.filter(is_closed=False, date__lt=hoy)
        total = sesiones.count()
        if total == 0:
            self.stdout.write(" → No hay sesiones antiguas abiertas.")
            return 0

        for s in sesiones:
            AttendanceService.close_session(s, by_user=sistema)
        self.stdout.write(self.style.SUCCESS(f" → {total} sesión(es) cerrada(s)."))
        return total

    # -------------------------------------------------
    def recalcular_resumenes(self):
        """
        Recalcula todos los AttendanceSummary a partir de los registros existentes.
        """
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

        self.stdout.write(self.style.SUCCESS(f" → {len(grouped)} resúmenes recalculados."))
        return len(grouped)

    # -------------------------------------------------
    def actualizar_riesgos(self):
        """
        Actualiza el nivel de riesgo académico de cada estudiante según su porcentaje de ausencias injustificadas.
        """
        from academico.models import AcademicRisk, Student
        from asistencia.models_summary import AttendanceSummary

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

        self.stdout.write(self.style.SUCCESS(f" → {total_actualizados} estudiantes con riesgo actualizado."))
        return total_actualizados
