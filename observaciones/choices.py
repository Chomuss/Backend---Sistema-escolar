from __future__ import annotations

from django.db import models


# =========================
# Núcleo de la observación
# =========================
class ObservationType(models.TextChoices):
    ACADEMICA   = "ACA", "Académica"
    CONVIVENCIA = "CON", "Convivencia"
    ASISTENCIA  = "AST", "Asistencia / Puntualidad"
    SALUD_APOYO = "SAL", "Salud / Apoyos"
    TECNOLOGIA  = "TEC", "Uso de tecnologías"
    OTRO        = "OTR", "Otro"


class ObservationStatus(models.TextChoices):
    ABIERTA        = "OPEN", "Abierta"
    EN_SEGUIMIENTO = "SEGU", "En seguimiento"
    CERRADA        = "CERR", "Cerrada"


class Severity(models.TextChoices):
    BAJA     = "LOW", "Baja"
    MEDIA    = "MED", "Media"
    ALTA     = "HIG", "Alta"
    CRITICA  = "CRT", "Crítica"


# =========================
# Privacidad / Visibilidad
# =========================
class VisibilityScope(models.TextChoices):
    EQUIPO_CURSO              = "CUR", "Equipo del curso (docentes/utp asignados)"
    CONVIVENCIA_ESCOLAR       = "CON", "Convivencia/Inspectoría"
    ORIENTACION_PSICOSOCIAL   = "ORI", "Orientación / Psicosocial"
    DIRECCION_UTP             = "DIR", "Dirección / UTP"
    SOLO_AUTOR                = "OWN", "Sólo autor (borrador / preparación)"
    APODERADOS_CON_CONSENT    = "APO", "Apoderados (con consentimiento)"

class ConsentStatus(models.TextChoices):
    NO_APLICA   = "NAP", "No aplica"
    PENDIENTE   = "PEN", "Pendiente de consentimiento"
    CONCEDIDO   = "OK",  "Concedido"
    REVOCADO    = "REV", "Revocado"


# =========================
# Acciones / Derivaciones
# =========================
class ActionType(models.TextChoices):
    LLAMADO_APODERADO   = "LLA", "Llamado a apoderado"
    CITACION_APODERADO  = "CIT", "Citación a apoderado"
    DERIVACION_PDA      = "PDA", "Derivación a PDA/Apoyos"
    PLAN_APOYO          = "PLA", "Plan de apoyo / adecuaciones"
    COMPROMISO_ESCRITO  = "COM", "Compromiso escrito"
    SANCION_PEDAGOGICA  = "SAN", "Sanción pedagógica"
    REUNION_EQUIPO      = "REU", "Reunión de equipo"
    INFORME_EXTERNO     = "INF", "Informe/antecedente externo"


class ReferralType(models.TextChoices):
    A_PDA         = "PDA", "Programa de Apoyos (PDA)"
    A_ORIENTACION = "ORI", "Orientación/Psicosocial"
    A_CONVIVENCIA = "CON", "Convivencia/Inspectoría"
    A_DIRECCION   = "DIR", "Dirección/UTP"
    EXTERNO_SALUD = "SAL", "Red externa de salud/diagnóstico"
    OTRO          = "OTR", "Otro"


# =========================
# Estados auxiliares
# =========================
class FollowUpStatus(models.TextChoices):
    PENDIENTE   = "PEN", "Pendiente"
    EN_PROCESO  = "PRG", "En proceso"
    CUMPLIDO    = "CMP", "Cumplido"
    VENCIDO     = "VTO", "Vencido"
    CANCELADO   = "CAN", "Cancelado"


class Compliance(models.TextChoices):
    NO_APLICA  = "NAP", "No aplica"
    PARCIAL    = "PAR", "Parcial"
    TOTAL      = "TOT", "Total"
    INCUMPLIDO = "INC", "Incumplido"


# =========================
# Conjuntos / Helpers
# =========================
EDITABLE_STATUSES = {
    ObservationStatus.ABIERTA,
    ObservationStatus.EN_SEGUIMIENTO,
}

TERMINAL_STATUSES = {
    ObservationStatus.CERRADA,
}

SEVERITY_REQUIRES_STRICT_SCOPE = {
    Severity.ALTA,
    Severity.CRITICA,
}

SCOPES_ALLOW_GUARDIANS = {
    VisibilityScope.EQUIPO_CURSO,
    VisibilityScope.CONVIVENCIA_ESCOLAR,
    VisibilityScope.ORIENTACION_PSICOSOCIAL,
    VisibilityScope.DIRECCION_UTP,
    VisibilityScope.APODERADOS_CON_CONSENT,
}

TYPES_SUITABLE_FOR_PDA = {
    ObservationType.ACADEMICA,
    ObservationType.SALUD_APOYO,
    ObservationType.TECNOLOGIA,
}

__all__ = [
    "ObservationType",
    "ObservationStatus",
    "Severity",
    "VisibilityScope",
    "ConsentStatus",
    "ActionType",
    "ReferralType",
    "FollowUpStatus",
    "Compliance",
    "EDITABLE_STATUSES",
    "TERMINAL_STATUSES",
    "SEVERITY_REQUIRES_STRICT_SCOPE",
    "SCOPES_ALLOW_GUARDIANS",
    "TYPES_SUITABLE_FOR_PDA",
]
