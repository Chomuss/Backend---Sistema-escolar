# apps/asistencia/models_summary.py
from django.db import models
from django.utils import timezone


class AttendanceSummary(models.Model):
    student = models.ForeignKey("academico.Student", on_delete=models.CASCADE, verbose_name="Estudiante")
    course_subject = models.ForeignKey("academico.CourseSubject", on_delete=models.CASCADE, verbose_name="Curso–Asignatura")
    period = models.ForeignKey("academico.AcademicPeriod", on_delete=models.CASCADE, verbose_name="Período")

    total = models.PositiveIntegerField("Total sesiones", default=0)
    presentes = models.PositiveIntegerField("Presentes", default=0)
    ausentes = models.PositiveIntegerField("Ausentes", default=0)
    justificadas = models.PositiveIntegerField("Justificadas", default=0)
    atrasos = models.PositiveIntegerField("Atrasos", default=0)

    actualizado_en = models.DateTimeField("Actualizado en", default=timezone.now)

    class Meta:
        db_table = "att_summary"
        verbose_name = "Resumen de Asistencia"
        verbose_name_plural = "Resúmenes de Asistencia"
        unique_together = ("student", "course_subject", "period")
        indexes = [
            models.Index(fields=["student", "period"], name="ix_attsum_student_period"),
            models.Index(fields=["course_subject"], name="ix_attsum_course_subject"),
        ]

    def __str__(self):
        return f"{self.student} · {self.course_subject} ({self.period})"
