# apps/notificaciones/backends/email_backend.py
from __future__ import annotations

import time

from django.conf import settings
from django.core.mail import send_mail

from ..choices import DeliveryOutcome
from ..models import DeliveryLog
from .base import BaseBackend, DeliveryResult


class EmailBackend(BaseBackend):
    """
    Ejemplo mínimo. Reemplaza por integración real (Sendgrid, SES, etc.)
    """
    def send(self, notification):
        t0 = time.perf_counter()
        try:
            send_mail(
                subject=notification.subject_rendered or "[Notificación]",
                message=notification.body_rendered or "",
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                recipient_list=[notification.recipient.email] if notification.recipient and notification.recipient.email else [],
                fail_silently=False,
                html_message=notification.body_rendered if notification.body_rendered and "<" in notification.body_rendered else None,
            )
            outcome = DeliveryOutcome.SUCCESS
            code = "250"
            body = "OK"
            error = ""
        except Exception as ex:
            outcome = DeliveryOutcome.PERMFAIL
            code = "500"
            body = ""
            error = str(ex)

        latency = int((time.perf_counter() - t0) * 1000)
        DeliveryLog.objects.create(
            notification=notification,
            backend="email",
            outcome=outcome,
            response_code=code,
            response_body=body,
            error=error,
            latency_ms=latency,
        )
        return DeliveryResult(outcome=outcome, response_code=code, response_body=body, error=error, latency_ms=latency)
