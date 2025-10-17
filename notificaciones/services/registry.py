from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..choices import Channel, EventCategory, Priority, Severity


@dataclass(frozen=True)
class EventDef:
    key: str
    category: str = EventCategory.SISTEMA
    default_channels: list[str] = field(default_factory=lambda: [Channel.WEB])
    variables: Mapping[str, str] = field(default_factory=dict)   # nombre -> descripción
    severity: str = Severity.INFO
    priority: int = Priority.NORMAL

class _Registry:
    def __init__(self):
        self._events: dict[str, EventDef] = {}

    def register(self, event: EventDef) -> None:
        self._events[event.key] = event

    def get(self, key: str) -> EventDef | None:
        return self._events.get(key)

    def channels_for(self, key: str) -> list[str]:
        ev = self.get(key)
        return list(ev.default_channels) if ev else [Channel.WEB]

    def variables_for(self, key: str) -> Mapping[str, str]:
        ev = self.get(key)
        return ev.variables if ev else {}

    @property
    def events(self) -> dict[str, EventDef]:
        return dict(self._events)

registry = _Registry()

# =========================
# Eventos base (seed)
# =========================
registry.register(EventDef(
    key="mensajeria.nuevo_mensaje",
    category=EventCategory.MENSAJERIA,
    default_channels=[Channel.WEB],
    severity=Severity.INFO,
    priority=Priority.NORMAL,
    variables={
        "thread_id": "ID del hilo",
        "message_id": "ID del mensaje",
        "sender_username": "Nombre de usuario del remitente",
        "preview": "Extracto del mensaje",
    },
))
registry.register(EventDef(
    key="mensajeria.mencion",
    category=EventCategory.MENSAJERIA,
    default_channels=[Channel.WEB],
    severity=Severity.INFO,
    priority=Priority.HIGH,
    variables={
        "thread_id": "ID del hilo",
        "message_id": "ID del mensaje",
        "sender_username": "Nombre del que menciona",
        "preview": "Extracto del mensaje",
    },
))
registry.register(EventDef(
    key="inventario.reserva_aprobada",
    category=EventCategory.INVENTARIO,
    default_channels=[Channel.WEB],
    severity=Severity.INFO,
    priority=Priority.NORMAL,
    variables={
        "reservation_id": "ID de la reserva",
        "start": "Fecha/hora inicio",
        "end": "Fecha/hora fin",
    },
))
registry.register(EventDef(
    key="evaluaciones.publicacion_nota",
    category=EventCategory.EVALUACIONES,
    default_channels=[Channel.WEB],
    severity=Severity.INFO,
    priority=Priority.NORMAL,
    variables={
        "assessment_id": "ID de la evaluación",
        "course_name": "Curso/Asignatura",
        "grade": "Nota",
    },
))

registry.register(EventDef(
    key="observaciones.registro_nuevo",
    category=EventCategory.OBSERVACIONES,
    default_channels=[Channel.WEB],
    variables={"observation_id": "ID", "student_id": "Alumno", "title": "Título", "type": "Tipo", "severity": "Severidad"},
))
registry.register(EventDef(
    key="observaciones.seguimiento_vencido",
    category=EventCategory.OBSERVACIONES,
    default_channels=[Channel.WEB],
    variables={"observation_id": "ID", "followup_id": "ID FUP", "title": "Título", "due_at": "Fecha objetivo"},
))
registry.register(EventDef(
    key="observaciones.compartida_apoderado",
    category=EventCategory.OBSERVACIONES,
    default_channels=[Channel.WEB],
    variables={"observation_id": "ID", "title": "Título", "shared_at": "Fecha compartida"},
))
