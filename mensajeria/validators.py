from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError

from .choices import (
    THREAD_TYPES_BROADCAST,
    ParticipantRole,
    ThreadType,
)
from .models import Block, Thread, ThreadParticipant

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# =========================
# Errores tipificados
# =========================
@dataclass
class BusinessError(Exception):
    code: str
    message: str
    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


# =========================
# Helpers de membresía
# =========================
def ensure_user_in_thread(user: User, thread: Thread) -> ThreadParticipant:
    try:
        return ThreadParticipant.objects.get(thread=thread, user=user)
    except ThreadParticipant.DoesNotExist:
        raise PermissionDenied("No perteneces a este hilo.")

def ensure_users_in_thread(users: Iterable[User], thread: Thread) -> None:
    user_ids = [u.id if hasattr(u, "id") else int(u) for u in users]
    count = ThreadParticipant.objects.filter(thread=thread, user_id__in=user_ids).count()
    if count != len(set(user_ids)):
        raise PermissionDenied("Uno o más usuarios no pertenecen al hilo.")

def ensure_can_manage_thread(actor: User, thread: Thread) -> ThreadParticipant:
    tp = ensure_user_in_thread(actor, thread)
    if tp.role in (ParticipantRole.ADMIN, ParticipantRole.OWNER) or thread.created_by_id == actor.id:
        return tp
    raise PermissionDenied("No tienes permisos para gestionar el hilo.")


# =========================
# Bloqueos y envío
# =========================
def is_blocked(a: int, b: int) -> bool:
    return Block.objects.filter(blocked_by_id=a, blocked_user_id=b).exists() or \
           Block.objects.filter(blocked_by_id=b, blocked_user_id=a).exists()

def validate_can_message(sender: User, thread: Thread) -> None:
    tp = ensure_user_in_thread(sender, thread)

    if thread.type == ThreadType.DIRECT:
        other_ids = list(
            ThreadParticipant.objects.filter(thread=thread).exclude(user=sender).values_list("user_id", flat=True)
        )
        if other_ids:
            other_id = other_ids[0]
            if is_blocked(sender.id, other_id):
                raise PermissionDenied("No puedes enviar mensajes debido a un bloqueo entre usuarios.")

    if thread.type in THREAD_TYPES_BROADCAST:
        if not (tp.role in (ParticipantRole.OWNER, ParticipantRole.ADMIN) or thread.created_by_id == sender.id):
            raise PermissionDenied("Sólo administradores pueden enviar en hilos de difusión.")


# =========================
# Participantes por tipo de hilo
# =========================
def validate_direct_participants(new_participant_ids: Sequence[int]) -> None:
    uniq = sorted(set(int(i) for i in new_participant_ids))
    if len(uniq) != 2:
        raise ValidationError("Un hilo directo debe tener exactamente 2 participantes.")
    if uniq[0] == uniq[1]:
        raise ValidationError("No puedes crear un hilo directo contigo mismo.")

def validate_group_participants(new_participant_ids: Sequence[int]) -> None:
    if len(set(new_participant_ids)) < 2:
        raise ValidationError("Un grupo requiere al menos 2 participantes.")


# =========================
# Adjuntos
# =========================
ALLOWED_CONTENT_TYPES = {
    "image/jpeg", "image/png", "image/gif",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
}
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024  # 25 MB

def validate_attachments(files: Iterable) -> None:
    for f in files or []:
        content_type = getattr(f, "content_type", None)
        size = getattr(f, "size", None)
        if content_type and content_type not in ALLOWED_CONTENT_TYPES:
            raise ValidationError(f"Tipo de archivo no permitido: {content_type}")
        if size is not None and size > MAX_ATTACHMENT_SIZE:
            raise ValidationError(f"Archivo supera el tamaño máximo permitido (25MB): {getattr(f, 'name', '')}")


# =========================
# Cambios de rol
# =========================
def validate_role_change(thread: Thread, actor: User, target: User, new_role: str) -> None:
    actor_tp = ensure_can_manage_thread(actor, thread)
    target_tp = ensure_user_in_thread(target, thread)

    if actor_tp.role not in (ParticipantRole.OWNER, ParticipantRole.ADMIN) and thread.created_by_id != actor.id:
        raise PermissionDenied("No puedes cambiar roles en este hilo.")

    if target_tp.role == ParticipantRole.OWNER and new_role != ParticipantRole.OWNER:
        owners_left = ThreadParticipant.objects.filter(thread=thread, role=ParticipantRole.OWNER)\
                                               .exclude(user=target).count()
        if owners_left == 0:
            raise ValidationError("No se puede degradar al último propietario del hilo.")


# =========================
# Propiedades de hilo
# =========================
def validate_thread_rename(thread: Thread, actor: User, new_title: str) -> None:
    if thread.type == ThreadType.DIRECT:
        raise ValidationError("Los hilos directos no se renombran.")
    if not new_title or not new_title.strip():
        raise ValidationError("El título no puede quedar vacío.")
    ensure_can_manage_thread(actor, thread)
