from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from .choices import (
    EDITABLE_STATUSES,
    TERMINAL_STATUSES,
    Compliance,
    ConsentStatus,
    FollowUpStatus,
    VisibilityScope,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore

    from .models import FollowUp, Observation
else:
    User = get_user_model()


# =========================================================
# Config & Constantes
# =========================================================
OBS_ALLOWED_CONTENT_TYPES = getattr(settings, "OBS_ALLOWED_CONTENT_TYPES", {
    "image/jpeg", "image/png", "image/gif",
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
})
OBS_MAX_ATTACHMENT_MB = int(getattr(settings, "OBS_MAX_ATTACHMENT_MB", 25))
OBS_MAX_ATTACHMENT_SIZE = OBS_MAX_ATTACHMENT_MB * 1024 * 1024


# =========================================================
# Errores tipificados
# =========================================================
@dataclass
class BusinessError(Exception):
    code: str
    message: str
    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


# =========================================================
# Validaciones de archivo/adjuntos
# =========================================================
def validate_attachment_file(file_obj) -> None:
    ctype = getattr(file_obj, "content_type", None)
    size = int(getattr(file_obj, "size", 0) or 0)
    name = getattr(file_obj, "name", "file")

    if ctype and ctype not in OBS_ALLOWED_CONTENT_TYPES:
        raise ValidationError(f"Tipo de archivo no permitido: {ctype}")

    if size > OBS_MAX_ATTACHMENT_SIZE:
        raise ValidationError(
            f"Archivo '{name}' supera el tamaño máximo permitido ({OBS_MAX_ATTACHMENT_MB}MB)."
        )


def validate_attachments(files: Iterable) -> None:
    for f in files or []:
        validate_attachment_file(f)


# =========================================================
# Reglas de Observación (crear/editar/cerrar/compartir)
# =========================================================
def ensure_editable(obs: Observation) -> None:
    if obs.status not in EDITABLE_STATUSES:
        raise ValidationError("La observación no se puede editar en su estado actual.")


def validate_observation_create(obs: Observation) -> None:
    if not obs.title.strip() or not obs.summary.strip():
        raise ValidationError("Título y descripción son obligatorios.")

    if obs.sensitive and obs.visibility_scope == VisibilityScope.EQUIPO_CURSO:
        pass

    if obs.shared_with_guardians:
        if obs.consent_status not in {ConsentStatus.CONCEDIDO, ConsentStatus.PENDIENTE}:
            raise ValidationError("No se puede marcar como 'compartida' sin consentimiento concedido o pendiente.")
        if obs.sensitive and obs.consent_status != ConsentStatus.CONCEDIDO:
            raise ValidationError("Contenido sensible requiere consentimiento concedido para compartir.")


def validate_observation_update(old: Observation, new: Observation) -> None:
    ensure_editable(old)

    if old.sensitive and new.visibility_scope == VisibilityScope.EQUIPO_CURSO:
        pass

    if new.shared_with_guardians:
        if new.consent_status not in {ConsentStatus.CONCEDIDO, ConsentStatus.PENDIENTE}:
            raise ValidationError("Para compartir con apoderados debe haber consentimiento concedido o pendiente.")
        if new.sensitive and new.consent_status != ConsentStatus.CONCEDIDO:
            raise ValidationError("No se puede compartir contenido sensible sin consentimiento concedido.")


def validate_close_observation(obs: Observation) -> None:
    if obs.status in TERMINAL_STATUSES:
        raise ValidationError("La observación ya está cerrada.")


def validate_share_to_guardians(obs: Observation) -> None:
    if obs.consent_status not in {ConsentStatus.CONCEDIDO, ConsentStatus.PENDIENTE}:
        raise ValidationError("Debe registrar consentimiento antes de compartir.")
    if obs.sensitive and obs.consent_status != ConsentStatus.CONCEDIDO:
        raise ValidationError("Contenido sensible requiere consentimiento concedido para compartir.")


# =========================================================
# Reglas de FollowUp / Action
# =========================================================
def validate_followup_transition(fup: FollowUp, new_status: str) -> None:
    if fup.status == FollowUpStatus.CUMPLIDO and new_status != FollowUpStatus.CUMPLIDO:
        raise ValidationError("Un seguimiento ya cumplido no puede reabrirse.")
    # Válidas: PEN->PRG/CMP/CAN/VTO, PRG->CMP/CAN/VTO
    if fup.status not in {FollowUpStatus.PENDIENTE, FollowUpStatus.EN_PROCESO}:
        # Si está VENCIDO se permite pasar a CUMPLIDO/CANCELADO
        if fup.status == FollowUpStatus.VENCIDO and new_status not in {FollowUpStatus.CUMPLIDO, FollowUpStatus.CANCELADO}:
            raise ValidationError("Seguimiento vencido solo puede cerrarse (cumplido o cancelado).")


def validate_action_compliance_change(compliance: str) -> None:
    if compliance not in {Compliance.NO_APLICA, Compliance.PARCIAL, Compliance.TOTAL, Compliance.INCUMPLIDO}:
        raise ValidationError("Valor de cumplimiento inválido.")
