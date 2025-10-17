from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .choices import FollowUpStatus
from .models import FollowUp, Observation
from .services.notify import notify_followup_due, notify_new_observation


def _default_recipients_for_observation(obs: Observation) -> list:
    recipients: list = []
    if obs.author:
        recipients.append(obs.author)
    if obs.coauthor and obs.coauthor_id != getattr(obs.author, "id", None):
        recipients.append(obs.coauthor)

    User = get_user_model()
    dir_users = User.objects.filter(groups__name__in=["direccion", "utp"]).distinct()
    recipients.extend(list(dir_users))

    return list({u.id: u for u in recipients if getattr(u, "id", None)}.values())

@receiver(post_save, sender=Observation)
def on_observation_created(sender, instance: Observation, created: bool, **kwargs):
    if created:
        recipients = _default_recipients_for_observation(instance)
        if recipients:
            notify_new_observation(instance, recipients)

@receiver(post_save, sender=FollowUp)
def on_followup_saved(sender, instance: FollowUp, created: bool, **kwargs):
    if created and instance.due_at and instance.due_at < instance.created_at or instance.status == FollowUpStatus.VENCIDO:
        notify_followup_due(instance, recipients=[instance.responsible] if instance.responsible_id else [])
