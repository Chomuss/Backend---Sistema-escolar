from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from ..choices import (
    ConsentStatus,
    VisibilityScope,
)
from ..models import Observation, ObservationAttachment, ObservationTag, ShareLog
from ..validators import (
    validate_attachments,
    validate_close_observation,
    validate_observation_create,
    validate_observation_update,
    validate_share_to_guardians,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# =========================
# Query helpers (seguridad)
# =========================
def queryset_for_user(user: User) -> QuerySet[Observation]:
    qs = Observation.objects.all()
    if user.is_staff:
        return qs

    base = Q(author=user) | Q(coauthor=user)

    # Equipo de curso (política simple): grupos con nombre 'docentes' dan acceso básico CUR
    if user.groups.filter(name__in=["docentes", "utp_curso"]).exists():
        base |= Q(visibility_scope__in=[VisibilityScope.EQUIPO_CURSO, VisibilityScope.APODERADOS_CON_CONSENT])

    if user.groups.filter(name__in=["convivencia", "inspector"]).exists():
        base |= Q(visibility_scope__in=[VisibilityScope.CONVIVENCIA_ESCOLAR, VisibilityScope.EQUIPO_CURSO])

    if user.groups.filter(name__in=["orientacion", "psicosocial"]).exists():
        base |= Q(visibility_scope__in=[VisibilityScope.ORIENTACION_PSICOSOCIAL, VisibilityScope.DIRECCION_UTP])

    if user.groups.filter(name__in=["direccion", "utp"]).exists():
        base |= Q(visibility_scope__in=[
            VisibilityScope.DIRECCION_UTP,
            VisibilityScope.ORIENTACION_PSICOSOCIAL,
            VisibilityScope.CONVIVENCIA_ESCOLAR,
            VisibilityScope.EQUIPO_CURSO,
            VisibilityScope.APODERADOS_CON_CONSENT,
        ])

    return qs.filter(base).distinct()


# =========================
# CRUD y acciones
# =========================
@transaction.atomic
def create_observation(
    *,
    author: User,
    student,
    course=None,
    type: str,
    severity: str,
    title: str,
    summary: str,
    occurred_at=None,
    sensitive: bool = False,
    visibility_scope: str = VisibilityScope.EQUIPO_CURSO,
    consent_status: str = ConsentStatus.NO_APLICA,
    consent_record: str = "",
    details: dict | None = None,
    tag_slugs: Sequence[str] | None = None,
    files: Iterable = (),
) -> Observation:
    obs = Observation(
        author=author, student=student, course=course,
        type=type, severity=severity, title=title, summary=summary,
        occurred_at=occurred_at or timezone.now(),
        sensitive=sensitive, visibility_scope=visibility_scope,
        consent_status=consent_status, consent_record=consent_record,
        details=details or {},
    )
    validate_observation_create(obs)
    obs.save()

    if tag_slugs:
        tags = list(ObservationTag.objects.filter(slug__in=tag_slugs, active=True))
        if tags:
            obs.tags.add(*tags)

    _attach_files(obs, author, files)
    return obs


@transaction.atomic
def update_observation(
    *,
    observation: Observation,
    actor: User,
    **changes,
) -> Observation:
    old = observation
    if not old.can_edit():
        raise ValidationError("La observación no se puede editar en su estado actual.")

    for k, v in changes.items():
        if hasattr(old, k):
            setattr(old, k, v)

    validate_observation_update(observation, observation)  # pasa old->new (ambos han mutado; ya validamos reglas)

    observation.save()

    tag_slugs = changes.get("tag_slugs")
    if tag_slugs is not None:
        tags = list(ObservationTag.objects.filter(slug__in=tag_slugs, active=True))
        observation.tags.set(tags)

    files = changes.get("files") or []
    _attach_files(observation, actor, files)
    return observation


def _attach_files(observation: Observation, actor: User, files: Iterable) -> None:
    validate_attachments(files)
    for f in files or []:
        ObservationAttachment.objects.create(
            observation=observation,
            title=getattr(f, "name", "")[:120],
            file=f,
            content_type=getattr(f, "content_type", "") or "",
            size=int(getattr(f, "size", 0) or 0),
            uploaded_by=actor,
        )


@transaction.atomic
def close_observation(*, observation: Observation, actor: User) -> Observation:
    validate_close_observation(observation)
    observation.close()
    return observation


@transaction.atomic
def share_with_guardians(
    *,
    observation: Observation,
    actor: User,
    reason: str = "",
    notes: str = "",
) -> Observation:
    validate_share_to_guardians(observation)
    observation.shared_with_guardians = True
    observation.last_shared_at = timezone.now()
    observation.save(update_fields=["shared_with_guardians", "last_shared_at", "updated_at"])
    ShareLog.objects.create(
        observation=observation, actor=actor, audience="apoderados",
        reason=reason[:140], notes=notes,
    )
    return observation


@transaction.atomic
def add_tags(*, observation: Observation, tag_slugs: Sequence[str]) -> Observation:
    tags = list(ObservationTag.objects.filter(slug__in=tag_slugs, active=True))
    if tags:
        observation.tags.add(*tags)
    return observation


@transaction.atomic
def remove_tags(*, observation: Observation, tag_slugs: Sequence[str]) -> Observation:
    tags = list(ObservationTag.objects.filter(slug__in=tag_slugs))
    if tags:
        observation.tags.remove(*tags)
    return observation
