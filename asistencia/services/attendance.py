from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from asistencia.models import AttendanceJustification, AttendanceRecord, AttendanceStatus


class AttendanceService:
    """
    Servicios de negocio para la gestión de asistencia.
    Encapsula operaciones que afectan múltiples modelos.
    """

    @staticmethod
    def close_session(session, by_user=None):
        """
        Cierra una sesión de asistencia y registra su hora de cierre.
        No realiza modificaciones si ya está cerrada.
        """
        if session.is_closed:
            return session

        with transaction.atomic():
            session.is_closed = True
            session.closed_at = timezone.now()
            if by_user:
                session.closed_by = by_user
            session.save(update_fields=["is_closed", "closed_at", "closed_by"])
        return session

    @staticmethod
    def apply_justification(record: AttendanceRecord, justification: AttendanceJustification):
        """
        Aplica una justificación aprobada a un registro de asistencia.
        Si la justificación no está aprobada, lanza error.
        """
        if justification.status != "APR":
            raise ValidationError("Solo se pueden aplicar justificaciones aprobadas.")
        if record.session.is_closed:
            raise ValidationError("La sesión está cerrada; no se puede modificar.")

        record.status = AttendanceStatus.JUSTIFICADA
        record.justification = justification
        record.updated_at = timezone.now()
        record.save(update_fields=["status", "justification", "updated_at"])
        return record

    @staticmethod
    def remove_justification(record: AttendanceRecord):
        """
        Revierte una justificación previamente aplicada.
        """
        if not record.justification:
            return record
        record.status = AttendanceStatus.AUSENTE
        record.justification = None
        record.updated_at = timezone.now()
        record.save(update_fields=["status", "justification", "updated_at"])
        return record

    @staticmethod
    def bulk_close_sessions(user=None):
        """
        Cierra todas las sesiones anteriores a la fecha actual.
        Retorna la cantidad de sesiones cerradas.
        """
        from asistencia.models import AttendanceSession

        today = timezone.localdate()
        sesiones = AttendanceSession.objects.filter(is_closed=False, date__lt=today)
        count = sesiones.count()
        for s in sesiones:
            AttendanceService.close_session(s, by_user=user)
        return count