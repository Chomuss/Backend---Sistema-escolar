# apps/pda/choices.py
from __future__ import annotations

from django.db import models


# ======================================================
# Derivación (Referral / Intake)
# ======================================================
class ReferralStatus(models.TextChoices):
    NEW         = "NEW", "Nueva"
    UNDER_REVIEW= "REV", "En evaluación"
    ACCEPTED    = "ACC", "Aceptada"
    REJECTED    = "REJ", "Rechazada"
    CANCELLED   = "CXL", "Cancelada"

class ReferralReason(models.TextChoices):
    ACADEMIC_LAG   = "ACL", "Rezago académico"
    ATTENTION      = "ATT", "Atención/TDAH"
    LANGUAGE       = "LAN", "Lenguaje/Comprensión"
    SOCIOEMOTIONAL = "SEM", "Socioemocional"
    BEHAVIOR       = "BEH", "Conducta"
    ABSENTEEISM    = "ABS", "Inasistencia"
    HEALTH         = "HLT", "Salud"
    OTHER          = "OTH", "Otro"

class Priority(models.TextChoices):
    LOW     = "LOW", "Baja"
    MEDIUM  = "MED", "Media"
    HIGH    = "HIG", "Alta"
    URGENT  = "URG", "Urgente"

class ConsentStatus(models.TextChoices):
    NOT_REQUESTED = "NRQ", "No solicitado"
    REQUESTED     = "REQ", "Solicitado"
    GRANTED       = "GRA", "Otorgado"
    DENIED        = "DEN", "Rechazado"
    REVOKED       = "RVK", "Revocado"

# ======================================================
# Plan Individual de Apoyo (PIA)
# ======================================================
class PlanStatus(models.TextChoices):
    DRAFT     = "DRF", "Borrador"
    ACTIVE    = "ACT", "Activo"
    ON_HOLD   = "HLD", "En pausa"
    COMPLETED = "CMP", "Completado"
    DROPPED   = "DRP", "Interrumpido"
    CANCELLED = "CXL", "Cancelado"

# Dominio/habilidad objetivo (referencial, ajustable)
class ObjectiveDomain(models.TextChoices):
    LITERACY        = "LIT", "Lectoescritura"
    NUMERACY        = "NUM", "Numeracidad"
    EXEC_FUNCTIONS  = "EXF", "Funciones ejecutivas"
    STUDY_SKILLS    = "STU", "Hábitos/Estrategias de estudio"
    SOCIOEMOTIONAL  = "SEM", "Socioemocional"
    BEHAVIOR        = "BEH", "Conducta/Normas"
    LANGUAGE        = "LAN", "Lenguaje/Comunicación"
    MOTOR           = "MOT", "Motricidad"
    OTHER           = "OTH", "Otro"

class ObjectiveStatus(models.TextChoices):
    OPEN        = "OPN", "Abierto"
    IN_PROGRESS = "PRG", "En progreso"
    ACHIEVED    = "ACH", "Logrado"
    PARTIAL     = "PAR", "Parcialmente logrado"
    NOT_ACHIEVED= "NAC", "No logrado"
    DROPPED     = "DRP", "Interrumpido"

# Adecuaciones no significativas (referencial)
class AccommodationType(models.TextChoices):
    EXTRA_TIME          = "EXT", "Tiempo adicional"
    REDUCED_ITEMS       = "RED", "Reducción de ítems"
    ORAL_ASSESSMENT     = "ORA", "Evaluación oral"
    VISUAL_SUPPORTS     = "VIS", "Apoyos visuales"
    CHUNK_INSTRUCTIONS  = "CHK", "Instrucciones fragmentadas"
    SEATING_ADJUSTMENT  = "SEA", "Ubicación preferente"
    SCHEDULED_BREAKS    = "BRK", "Pausas programadas"
    READER_SCRIBE       = "RSC", "Lector/Escribiente"
    TECH_AID            = "TEC", "Apoyo tecnológico"
    OTHER               = "OTH", "Otra"

# Estrategias pedagógicas (referencial)
class StrategyType(models.TextChoices):
    INDIVIDUAL_SUPPORT  = "IND", "Apoyo individual"
    SMALL_GROUP         = "GRP", "Pequeño grupo"
    CO_TEACHING         = "COT", "Co-enseñanza"
    TUTORING            = "TUT", "Tutorías"
    MULTISENSORY        = "MLS", "Multisensorial"
    METACOGNITIVE       = "MTA", "Metacognitivas"
    BEHAVIOR_PLAN       = "BPL", "Plan conductual"
    OTHER               = "OTH", "Otra"

# ======================================================
# Sesiones de apoyo
# ======================================================
class SessionType(models.TextChoices):
    INDIVIDUAL     = "IND", "Individual"
    SMALL_GROUP    = "GRP", "Grupal (pequeño grupo)"
    FAMILY_MEETING = "FAM", "Reunión con familia"
    TEACHER_MEET   = "TCH", "Reunión con docente"
    OBSERVATION    = "OBS", "Observación en aula"
    WORKSHOP       = "WRK", "Taller/Capacitación"

class SessionStatus(models.TextChoices):
    SCHEDULED  = "SCH", "Agendada"
    ATTENDED   = "ATT", "Asistida"
    LATE       = "LAT", "Atraso"
    EXCUSED    = "EXC", "Justificada"
    MISSED     = "MIS", "Ausente"
    CANCELLED  = "CXL", "Cancelada"

class AttendanceMark(models.TextChoices):
    PRESENT     = "P", "Presente"
    LATE        = "L", "Atraso"
    EXCUSED     = "E", "Justificado"
    ABSENT      = "A", "Ausente"

# ======================================================
# Comunicaciones y revisiones
# ======================================================
class CommunicationChannel(models.TextChoices):
    IN_PERSON = "F2F", "Presencial"
    PHONE     = "PHN", "Teléfono"
    EMAIL     = "EML", "Correo"
    NOTE      = "NTE", "Nota/Documento"
    PLATFORM  = "PLT", "Plataforma/Mensajería"
    OTHER     = "OTH", "Otro"

class CommunicationAudience(models.TextChoices):
    GUARDIAN = "GUA", "Apoderado"
    TEACHER  = "TCH", "Docente"
    STUDENT  = "STD", "Estudiante"
    OTHER    = "OTH", "Otro"

class ReviewOutcome(models.TextChoices):
    CONTINUE   = "CNT", "Continuar sin cambios"
    ADJUST     = "ADJ", "Ajustar plan/objetivos"
    CLOSE_OK   = "CLS", "Cerrar por logro"
    ESCALATE   = "ESC", "Escalar (PIE/externo)"

# ======================================================
# Cierre/Alta
# ======================================================
class ExitType(models.TextChoices):
    DISCHARGE_SUCCESS = "DSC", "Alta por cumplimiento"
    TRANSFER_TO_PIE   = "PIE", "Derivado a PIE"
    TRANSFER_EXTERNAL = "EXT", "Derivado externo"
    SCHOOL_CHANGE     = "MOV", "Cambio de establecimiento"
    DROP_OUT          = "DRP", "Deserción"
    OTHER             = "OTH", "Otro"

class RiskLevel(models.TextChoices):
    LOW      = "LOW", "Bajo"
    MODERATE = "MOD", "Moderado"
    HIGH     = "HIG", "Alto"

# ======================================================
# Exportaciones
# ======================================================
class ExportFormat(models.TextChoices):
    PDF = "PDF", "PDF"
    CSV = "CSV", "CSV"

# ======================================================
# Conjuntos utilitarios (para validadores, servicios y métricas)
# ======================================================
REFERRAL_ACTIVE_STATUSES = {ReferralStatus.NEW, ReferralStatus.UNDER_REVIEW, ReferralStatus.ACCEPTED}
PLAN_ACTIVE_STATUSES     = {PlanStatus.ACTIVE, PlanStatus.ON_HOLD}
PLAN_CLOSING_STATUSES    = {PlanStatus.COMPLETED, PlanStatus.DROPPED, PlanStatus.CANCELLED}

SESSION_COUNT_AS_ATTENDED = {SessionStatus.ATTENDED, SessionStatus.LATE}
SESSION_COUNT_AS_MISSED   = {SessionStatus.MISSED}
ATTENDANCE_PRESENT_MARKS  = {AttendanceMark.PRESENT, AttendanceMark.LATE, AttendanceMark.EXCUSED}
ATTENDANCE_ABSENCE_MARKS  = {AttendanceMark.ABSENT}

CONSENT_REQUIRED_STATES   = {ConsentStatus.REQUESTED, ConsentStatus.GRANTED}
