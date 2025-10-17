# apps/salas/choices.py
from __future__ import annotations

from django.db import models


# =========================
# Sala
# =========================
class RoomType(models.TextChoices):
    CLASSROOM     = "CLS", "Sala de clases"
    LAB_COMPUTER  = "LPC", "Laboratorio de informática"
    LAB_SCIENCE   = "LPS", "Laboratorio de ciencias"
    AUDITORIUM    = "AUD", "Auditorio"
    LIBRARY       = "LIB", "Biblioteca"
    MEETING       = "MTG", "Sala de reuniones"
    GYM           = "GYM", "Gimnasio"
    ART           = "ART", "Sala de arte"
    MUSIC         = "MUS", "Sala de música"
    MULTIPURPOSE  = "MUL", "Sala multiuso"
    OTHER         = "OTH", "Otra"


class RoomState(models.TextChoices):
    OPERATIONAL   = "OPR", "Operativa"
    MAINTENANCE   = "MTN", "En mantención"
    OUT_OF_SERVICE= "OOS", "Fuera de servicio"
    INACTIVE      = "INA", "Inactiva"


class SeatingLayout(models.TextChoices):
    TRADITIONAL   = "TRD", "Tradicional (filas)"
    U_SHAPE       = "USH", "En U"
    GROUP_TABLES  = "GRP", "Mesas grupales"
    AUDITORIUM    = "AUD", "Auditorio/teatro"
    LAB_STATIONS  = "LAB", "Estaciones de laboratorio"
    FLEXIBLE      = "FLX", "Flexible"


class AccessPolicy(models.TextChoices):
    OPEN        = "OPN", "Abierta (cualquiera autorizado puede reservar)"
    RESTRICTED  = "RST", "Restringida (requiere aprobación)"
    PRIVATE     = "PRV", "Privada (solo administradores de sala)"


class OccupancyStatus(models.TextChoices):
    FREE        = "FREE", "Libre"
    BUSY        = "BUSY", "Ocupada"
    SOON_BUSY   = "SOON", "Próximamente ocupada"


# =========================
# Equipamiento (catálogo)
# =========================
class EquipmentKind(models.TextChoices):
    PROJECTOR       = "PRJ", "Proyector"
    SMART_TV        = "TVS", "Pantalla/TV"
    WHITEBOARD      = "WBD", "Pizarra blanca"
    SMARTBOARD      = "SBD", "Pizarra inteligente"
    DOC_CAMERA      = "DOC", "Cámara de documentos"
    PC_SET          = "PCS", "Computadores/All-in-one"
    SOUND_SYSTEM    = "SND", "Sistema de sonido"
    MICROPHONES     = "MIC", "Micrófonos"
    WIFI_AP         = "WAP", "Punto de acceso WiFi"
    AC_UNIT         = "ACU", "Aire acondicionado"
    HEATING         = "HTG", "Calefacción"
    LAB_KIT         = "LAB", "Kit de laboratorio"
    THREE_D_PRINTER = "3DP", "Impresora 3D"
    OTHER           = "OTH", "Otro"


# =========================
# Reservas
# =========================
class ReservationStatus(models.TextChoices):
    DRAFT       = "DRF", "Borrador"
    PENDING     = "PND", "Pendiente de aprobación"
    APPROVED    = "APR", "Aprobada"
    REJECTED    = "REJ", "Rechazada"
    CANCELLED   = "CXL", "Cancelada"
    CHECKED_IN  = "CHK", "En curso (check-in)"
    NO_SHOW     = "NSH", "No asistió"
    COMPLETED   = "CMP", "Completada"


class ReservationPurpose(models.TextChoices):
    CLASS           = "CLS", "Clase regular"
    EXAM            = "EXM", "Evaluación/Examen"
    MEETING         = "MTG", "Reunión"
    WORKSHOP        = "WRK", "Taller/Capacitación"
    PARENT_MEETING  = "PAR", "Reunión de apoderados"
    CLUB_ACTIVITY   = "CLB", "Actividad de club"
    EVENT           = "EVT", "Evento"
    OTHER           = "OTH", "Otro"


class ReservationSource(models.TextChoices):
    MANUAL      = "MAN", "Carga manual"
    TIMETABLE   = "TTB", "Desde horarios (automático)"
    IMPORTED    = "IMP", "Importada"
    API         = "API", "API externa"


# =========================
# Cierres / indisponibilidad
# =========================
class ClosureReason(models.TextChoices):
    MAINTENANCE   = "MTN", "Mantención programada"
    CLEANING      = "CLN", "Limpieza/Sanitización"
    DAMAGE        = "DMG", "Daño/Seguridad"
    EVENT_BLOCK   = "EVT", "Bloqueo por evento"
    OTHER         = "OTH", "Otro"


# =========================
# Exportaciones
# =========================
class ExportFormat(models.TextChoices):
    ICS = "ICS", "Calendario (ICS)"
    CSV = "CSV", "CSV"
