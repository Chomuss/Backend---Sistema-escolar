from __future__ import annotations

from django.db import models


class ThreadType(models.TextChoices):
    DIRECT = "DIR", "Directo (1–1)"
    GROUP = "GRP", "Grupo"
    COURSE = "CRS", "Curso/Asignatura"
    BROADCAST = "BRC", "Difusión (solo emisor)"


class ParticipantRole(models.TextChoices):
    MEMBER = "MEM", "Miembro"
    ADMIN = "ADM", "Administrador"
    OWNER = "OWN", "Propietario"


class MessageType(models.TextChoices):
    TEXT = "TXT", "Texto"
    FILE = "FIL", "Archivo"
    SYSTEM = "SYS", "Sistema"

class MessageVisibility(models.TextChoices):
    ACTIVE = "ACT", "Activo"
    DELETED_SOFT = "SFT", "Eliminado (reversible)"
    HIDDEN = "HID", "Oculto (moderación)"  

class ReceiptStatus(models.TextChoices):
    DELIVERED = "DLV", "Entregado"
    READ = "RED", "Leído"


class SystemEvent(models.TextChoices):
    THREAD_CREATED = "TCR", "Hilo creado"
    THREAD_RENAMED = "TRN", "Hilo renombrado"
    PARTICIPANT_ADDED = "PAD", "Participante agregado"
    PARTICIPANT_REMOVED = "PRM", "Participante eliminado"
    PARTICIPANT_LEFT = "PLF", "Participante abandonó"
    ROLE_CHANGED = "RCH", "Rol de participante cambiado"
    MESSAGE_EDITED = "MED", "Mensaje editado"
    MESSAGE_DELETED = "MDL", "Mensaje eliminado"
    BROADCAST_SENT = "BRC", "Difusión enviada"


class MuteDuration(models.IntegerChoices):
    """Duraciones comunes para silenciar un hilo (en horas)."""
    H8 = 8, "8 horas"
    H24 = 24, "24 horas"
    D7 = 24 * 7, "7 días"
    D30 = 24 * 30, "30 días"
    FOREVER = -1, "Indefinido"


# =========================================================
# Conjuntos/ayudas para reglas de negocio
# =========================================================

THREAD_TYPES_WITH_ROLES = {ThreadType.GROUP, ThreadType.COURSE}

THREAD_TYPES_BROADCAST = {ThreadType.BROADCAST}

EDITABLE_MESSAGE_TYPES = {MessageType.TEXT}

INACTIVE_VISIBILITIES = {MessageVisibility.DELETED_SOFT, MessageVisibility.HIDDEN}

READLIKE_RECEIPTS = {ReceiptStatus.READ}

MEMBERSHIP_SYSTEM_EVENTS = {
    SystemEvent.PARTICIPANT_ADDED,
    SystemEvent.PARTICIPANT_REMOVED,
    SystemEvent.PARTICIPANT_LEFT,
    SystemEvent.ROLE_CHANGED,
}

__all__ = [
    "ThreadType",
    "ParticipantRole",
    "MessageType",
    "MessageVisibility",
    "ReceiptStatus",
    "SystemEvent",
    "MuteDuration",
    "THREAD_TYPES_WITH_ROLES",
    "THREAD_TYPES_BROADCAST",
    "EDITABLE_MESSAGE_TYPES",
    "INACTIVE_VISIBILITIES",
    "READLIKE_RECEIPTS",
    "MEMBERSHIP_SYSTEM_EVENTS",
]
