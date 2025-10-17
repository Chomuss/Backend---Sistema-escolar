# apps/notificaciones/choices.py
from __future__ import annotations

from django.db import models


# =========================
# Canales
# =========================
class Channel(models.TextChoices):
    WEB = "WEB", "In-App"
    EMAIL = "EML", "Email"
    PUSH = "PSH", "Push"
    SMS = "SMS", "SMS"


# =========================
# Estado de notificación
# (ciclo de vida)
# =========================
class NotificationStatus(models.TextChoices):
    PENDING = "PEN", "Pendiente"
    SCHEDULED = "SCH", "Programada"
    RETRYING = "RTY", "Reintentando"
    THROTTLED = "THR", "Limitada (throttle)"
    SENT = "SNT", "Enviada"
    DELIVERED = "DLV", "Entregada"
    READ = "RED", "Leída"
    FAILED = "FLD", "Fallida"
    CANCELED = "CAN", "Cancelada"


# =========================
# Severidad y Prioridad
# =========================
class Severity(models.TextChoices):
    INFO = "INF", "Informativa"
    WARNING = "WRN", "Advertencia"
    CRITICAL = "CRT", "Crítica"


class Priority(models.IntegerChoices):
    LOW = 10, "Baja"
    NORMAL = 20, "Normal"
    HIGH = 30, "Alta"
    URGENT = 40, "Urgente"


# =========================
# Preferencias de suscripción
# =========================
class SubscriptionPref(models.TextChoices):
    ENABLED = "ENA", "Habilitada"
    DISABLED = "DIS", "Deshabilitada"
    MENTIONS_ONLY = "MEN", "Sólo menciones"
    DIGEST_DAILY = "DGD", "Resumen diario"
    DIGEST_WEEKLY = "DGW", "Resumen semanal"


# =========================
# Categorías de evento
# (para agrupar/filtrar)
# =========================
class EventCategory(models.TextChoices):
    SISTEMA = "SYS", "Sistema"
    MENSAJERIA = "MSG", "Mensajería"
    INVENTARIO = "INV", "Inventario"
    HORARIOS = "SCH", "Horarios"
    EVALUACIONES = "EVA", "Evaluaciones"
    ASISTENCIA = "AST", "Asistencia"
    OBSERVACIONES = "OBS", "Observaciones"
    PDA = "PDA", "PDA/Apoyos"
    SALAS = "SAL", "Salas"
    USUARIOS = "USR", "Usuarios"


# =========================
# Resultado de entrega
# (por backend intento)
# =========================
class DeliveryOutcome(models.TextChoices):
    SUCCESS = "OK", "Éxito"
    TEMPFAIL = "TMP", "Fallo temporal"
    PERMFAIL = "PER", "Fallo permanente"
    SKIPPED = "SKP", "Omitido (preferencias)"
    THROTTLED = "THR", "Limitado (throttle)"
    SILENT_HOURS = "SLN", "Silencio/horario restringido"


# =========================
# Formatos de plantilla
# =========================
class TemplateFormat(models.TextChoices):
    PLAIN = "PLN", "Texto plano"
    HTML = "HTM", "HTML"
    MARKDOWN = "MD", "Markdown"
    JSON = "JSN", "JSON (push/web)"


# =========================
# Políticas de programación
# =========================
class SchedulePolicy(models.TextChoices):
    ASAP = "ASAP", "Enviar lo antes posible"
    ETA = "ETA", "Enviar a una hora exacta"
    WINDOW = "WND", "Enviar dentro de ventana"


# =========================
# Política de silencio
# =========================
class QuietPolicy(models.TextChoices):
    NONE = "NON", "Sin silencio"
    RESPECT = "RSP", "Respetar horas de silencio"
    FORCE = "FOR", "Forzar envío (ignorar silencio)"


# =========================
# Estrategias de throttling
# =========================
class ThrottleStrategy(models.TextChoices):
    PER_USER = "USR", "Por usuario"
    PER_TOPIC = "TPC", "Por tópico"
    PER_CHANNEL = "CHN", "Por canal"
    GLOBAL = "GLB", "Global"


# =========================
# Estados de lectura (in-app)
# =========================
class ReadState(models.TextChoices):
    UNREAD = "UNR", "No leída"
    READ = "RED", "Leída"


# =========================================================
# Conjuntos/Ayudas de negocio
# =========================================================
# Canales que aceptan contenido enriquecido (HTML/Markdown)
RICH_CONTENT_CHANNELS = {Channel.WEB, Channel.EMAIL}

# Canales con payload compacto (JSON/clave-valor)
STRUCTURED_PAYLOAD_CHANNELS = {Channel.PUSH, Channel.WEB}

# Estados terminales de una notificación
TERMINAL_STATUSES = {
    NotificationStatus.READ,
    NotificationStatus.DELIVERED,
    NotificationStatus.FAILED,
    NotificationStatus.CANCELED,
}

# Estados que representan “en tránsito”
INFLIGHT_STATUSES = {
    NotificationStatus.PENDING,
    NotificationStatus.SCHEDULED,
    NotificationStatus.RETRYING,
    NotificationStatus.THROTTLED,
    NotificationStatus.SENT,
}

# Severidades que deberían elevar prioridad automáticamente (política sugerida)
SEVERITY_IMPLY_PRIORITY = {
    Severity.CRITICAL: Priority.URGENT,
    Severity.WARNING: Priority.HIGH,
    Severity.INFO: Priority.NORMAL,
}

__all__ = [
    "Channel",
    "NotificationStatus",
    "Severity",
    "Priority",
    "SubscriptionPref",
    "EventCategory",
    "DeliveryOutcome",
    "TemplateFormat",
    "SchedulePolicy",
    "QuietPolicy",
    "ThrottleStrategy",
    "ReadState",
    "RICH_CONTENT_CHANNELS",
    "STRUCTURED_PAYLOAD_CHANNELS",
    "TERMINAL_STATUSES",
    "INFLIGHT_STATUSES",
    "SEVERITY_IMPLY_PRIORITY",
]
