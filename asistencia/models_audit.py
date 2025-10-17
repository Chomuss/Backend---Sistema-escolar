# apps/asistencia/models_audit.py
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class AuditAction(models.TextChoices):
    CREATED = "CREATED", "Creado"
    UPDATED = "UPDATED", "Actualizado"
    DELETED = "DELETED", "Eliminado"


class AuditLog(models.Model):
    timestamp = models.DateTimeField("Fecha/Hora", default=timezone.now)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        verbose_name="Usuario"
    )

    model_name = models.CharField("Modelo", max_length=100)
    object_id = models.CharField("ID Objeto", max_length=50, blank=True, default="")
    action = models.CharField("Acción", max_length=10, choices=AuditAction.choices)
    message = models.TextField("Descripción del evento", blank=True, default="")

    class Meta:
        db_table = "audit_log"
        verbose_name = "Registro de Auditoría"
        verbose_name_plural = "Registros de Auditoría"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["model_name", "action"], name="ix_audit_model_action"),
            models.Index(fields=["timestamp"], name="ix_audit_timestamp"),
        ]

    def __str__(self):
        usuario = self.user.username if self.user else "Sistema"
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.model_name} ({self.object_id}) - {self.action} por {usuario}"
