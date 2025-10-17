# apps/asistencia/signals.py
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from crum import get_current_user
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from notificaciones.models import Notification
from pda.models import Referral

from .models import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationStatus,
    TimeStampedModel,
)
from .models_audit import AuditAction, AuditLog
from .models_summary import AttendanceSummary
from .services.permissions import grant_session_permissions


# ======================================================
# 1. Auditoría automática (created_by / updated_by)
# ======================================================
@receiver(pre_save)
def asignar_usuario_auditoria(sender, instance, **kwargs):
    if not issubclass(sender, TimeStampedModel):
        return
    user = get_current_user()
    if not user or user.is_anonymous:
        return
    if hasattr(instance, "created_by") and instance._state.adding and not instance.created_by:
        instance.created_by = user
    if hasattr(instance, "updated_by"):
        instance.updated_by = user


# ======================================================
# 2. Registro en AuditLog (create / update / delete)
# ======================================================
@receiver(post_save)
def registrar_auditlog(sender, instance, created, **kwargs):
    if not issubclass(sender, TimeStampedModel):
        return
    user = get_current_user()
    try:
        AuditLog.objects.create(
            user=user if user and not user.is_anonymous else None,
            model_name=sender.__name__,
            object_id=str(instance.pk or ""),
            action=AuditAction.CREATED if created else AuditAction.UPDATED,
            message=f"{sender.__name__} {instance.pk} {'creado' if created else 'actualizado'} correctamente.",
        )
    except Exception as e:
        print(f"[AUDIT] Error registrando {sender.__name__}: {e}")


@receiver(post_delete)
def registrar_auditlog_eliminacion(sender, instance, **kwargs):
    if not issubclass(sender, TimeStampedModel):
        return
    user = get_current_user()
    try:
        AuditLog.objects.create(
            user=user if user and not user.is_anonymous else None,
            model_name=sender.__name__,
            object_id=str(instance.pk or ""),
            action=AuditAction.DELETED,
            message=f"{sender.__name__} eliminado: {instance}",
        )
    except Exception as e:
        print(f"[AUDIT] Error al registrar eliminación de {sender.__name__}: {e}")


# ======================================================
# 3. Creación automática de registros al crear sesión
# ======================================================
@receiver(post_save, sender=AttendanceSession)
def crear_registros_asistencia(sender, instance, created, **kwargs):
    if not created:
        return
    course = getattr(instance.course_subject, "course", None)
    if not course or not hasattr(course, "students"):
        return

    students = list(course.students.all())
    if not students:
        return

    with transaction.atomic():
        AttendanceRecord.objects.bulk_create(
            [
                AttendanceRecord(session=instance, student=s, status=AttendanceStatus.PRESENTE)
                for s in students
            ],
            ignore_conflicts=True,
        )
        instance.planned_students = len(students)
        instance.save(update_fields=["planned_students"])
    print(f"[AUTO] {len(students)} registros creados para la sesión {instance.id}.")


# ======================================================
# 4. Sincronización automática de justificaciones
# ======================================================
@receiver(post_save, sender=AttendanceJustification)
def sincronizar_justificacion(sender, instance, **kwargs):
    records = AttendanceRecord.objects.filter(
        Q(session=instance.session) | Q(session__date=instance.date),
        student=instance.student,
    )

    updated = 0
    with transaction.atomic():
        if instance.status == JustificationStatus.APROBADA:
            for r in records:
                r.status = AttendanceStatus.JUSTIFICADA
                r.justification = instance
                r.updated_at = timezone.now()
                r.save(update_fields=["status", "justification", "updated_at"])
                updated += 1

        elif instance.status in [JustificationStatus.RECHAZADA, JustificationStatus.ANULADA]:
            for r in records.filter(justification=instance):
                r.status = AttendanceStatus.AUSENTE
                r.justification = None
                r.updated_at = timezone.now()
                r.save(update_fields=["status", "justification", "updated_at"])
                updated += 1
    if updated:
        print(f"[SYNC] {updated} registros sincronizados por cambio de estado {instance.status}.")


# ======================================================
# 5. Permisos por objeto (django-guardian)
# ======================================================
@receiver(post_save, sender=AttendanceSession)
def asignar_permisos_sesion(sender, instance, created, **kwargs):
    if created and instance.taken_by_id:
        grant_session_permissions(instance, instance.taken_by)


# ======================================================
# 6. Bloqueo de eliminación con registros
# ======================================================
@receiver(pre_delete, sender=AttendanceSession)
def evitar_eliminar_sesion_con_registros(sender, instance, **kwargs):
    if instance.records.exists():
        raise ValidationError(
            f"No se puede eliminar la sesión {instance.id}, tiene registros asociados."
        )


# ======================================================
# 7. Notificación por ausentismo semanal
# ======================================================
@receiver(post_save, sender=AttendanceRecord)
def alerta_ausentismo_recurrente(sender, instance, **kwargs):
    if instance.status != AttendanceStatus.AUSENTE:
        return
    inicio = instance.session.date - timedelta(days=7)
    fin = instance.session.date
    count = AttendanceRecord.objects.filter(
        student=instance.student,
        status=AttendanceStatus.AUSENTE,
        session__date__range=(inicio, fin),
    ).count()
    if count >= 3:
        print(f"[ALERTA] {instance.student_id}: {count} ausencias injustificadas en 7 días.")


# ======================================================
# 8. Recalculo de AttendanceSummary
# ======================================================
@receiver(post_save, sender=AttendanceRecord)
def actualizar_resumen(sender, instance, **kwargs):
    session = instance.session
    student = instance.student
    summary, _ = AttendanceSummary.objects.get_or_create(
        student=student,
        course_subject=session.course_subject,
        period=session.period,
    )
    qs = AttendanceRecord.objects.filter(
        session__course_subject=session.course_subject, student=student
    )
    summary.total = qs.count()
    summary.presentes = qs.filter(status=AttendanceStatus.PRESENTE).count()
    summary.ausentes = qs.filter(status=AttendanceStatus.AUSENTE).count()
    summary.justificadas = qs.filter(status=AttendanceStatus.JUSTIFICADA).count()
    summary.atrasos = qs.filter(status=AttendanceStatus.ATRASO).count()
    summary.actualizado_en = timezone.now()
    summary.save()


# ======================================================
# 9. Derivación automática por ausentismo prolongado
# ======================================================
@receiver(post_save, sender=AttendanceSummary)
def derivar_por_ausentismo(sender, instance, **kwargs):
    if instance.total == 0:
        return
    porcentaje = Decimal(instance.justificadas) / Decimal(instance.total) * 100
    if porcentaje < 10:
        return
    existe = Referral.objects.filter(
        student=instance.student,
        type="AUS_PROL",
        status__in=["PENDIENTE", "EN_PROCESO"],
    ).exists()
    if not existe:
        Referral.objects.create(
            student=instance.student,
            type="AUS_PROL",
            reason=f"Ausentismo prolongado: {porcentaje:.1f}% de sesiones justificadas médicamente.",
            created_at=timezone.now(),
        )
        print(f"[PDA] Derivación creada para {instance.student} ({porcentaje:.1f}%).")


# ======================================================
# 10. Notificación automática a apoderado
# ======================================================
@receiver(post_save, sender=AttendanceJustification)
def notificar_apoderado(sender, instance, **kwargs):
    if instance.status not in [JustificationStatus.APROBADA, JustificationStatus.RECHAZADA]:
        return
    guardians = getattr(instance.student, "guardians", None)
    if not guardians:
        return
    estado = "aprobada" if instance.status == JustificationStatus.APROBADA else "rechazada"
    for g in guardians.all():
        Notification.objects.create(
            recipient=g,
            title=f"Justificación {estado.capitalize()} de {instance.student}",
            message=f"La justificación del día {instance.date:%d/%m/%Y} fue {estado}.",
            category="ASISTENCIA",
            created_at=timezone.now(),
        )
    print(f"[NOTIF] Enviada notificación a apoderados de {instance.student} ({estado}).")
