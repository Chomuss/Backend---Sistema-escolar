from __future__ import annotations

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Referral, Session, SessionAttendance, SupportPlan
from .services import notify_plan_event, notify_referral_event, notify_session_event


def _default_recipients_referral(ref: Referral):
    ppl = set()
    if ref.referred_by_id and ref.referred_by:
        ppl.add(ref.referred_by)
    if ref.co_referred_by_id and ref.co_referred_by:
        ppl.add(ref.co_referred_by)
    # managers PDA (si existen)
    try:
        from django.contrib.auth import get_user_model
        User = get_user_model()
        managers = User.objects.filter(groups__name__in=["pda", "utp", "direccion"]).distinct()
        for u in managers:
            ppl.add(u)
    except Exception:
        pass
    return list(ppl)


def _default_recipients_plan(plan: SupportPlan):
    ppl = set(_default_recipients_referral(plan.referral))
    if plan.owner_id and plan.owner:
        ppl.add(plan.owner)
    return list(ppl)


def _default_recipients_session(ses: Session):
    ppl = set(_default_recipients_referral(ses.referral))
    if ses.professional_id and ses.professional:
        ppl.add(ses.professional)
    return list(ppl)


# Guardar estado anterior
@receiver(pre_save, sender=Referral)
def _referral_pre(sender, instance: Referral, **kwargs):
    if instance.pk:
        try:
            instance._old_status = Referral.objects.only("status").get(pk=instance.pk).status
        except Referral.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None

@receiver(post_save, sender=Referral)
def _referral_post(sender, instance: Referral, created: bool, **kwargs):
    recipients = _default_recipients_referral(instance)
    if created:
        notify_referral_event("pda.referral.created", recipients=recipients, referral=instance)
    old = getattr(instance, "_old_status", None)
    if old != instance.status:
        notify_referral_event(f"pda.referral.status.{instance.status}", recipients=recipients, referral=instance)


@receiver(pre_save, sender=SupportPlan)
def _plan_pre(sender, instance: SupportPlan, **kwargs):
    if instance.pk:
        try:
            instance._old_status = SupportPlan.objects.only("status").get(pk=instance.pk).status
        except SupportPlan.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None

@receiver(post_save, sender=SupportPlan)
def _plan_post(sender, instance: SupportPlan, created: bool, **kwargs):
    recipients = _default_recipients_plan(instance)
    if created:
        notify_plan_event("pda.plan.created", recipients=recipients, plan=instance)
    old = getattr(instance, "_old_status", None)
    if old != instance.status:
        notify_plan_event(f"pda.plan.status.{instance.status}", recipients=recipients, plan=instance)


@receiver(pre_save, sender=Session)
def _session_pre(sender, instance: Session, **kwargs):
    if instance.pk:
        try:
            old = Session.objects.only("status", "start", "end").get(pk=instance.pk)
            instance._old_status = old.status
            instance._old_start = old.start
            instance._old_end = old.end
        except Session.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None

@receiver(post_save, sender=Session)
def _session_post(sender, instance: Session, created: bool, **kwargs):
    recipients = _default_recipients_session(instance)
    if created:
        notify_session_event("pda.session.created", recipients=recipients, session=instance)
    old = getattr(instance, "_old_status", None)
    if old != instance.status:
        notify_session_event(f"pda.session.status.{instance.status}", recipients=recipients, session=instance)
    # cambio de horario
    if not created and (getattr(instance, "_old_start", None) != instance.start or getattr(instance, "_old_end", None) != instance.end):
        notify_session_event("pda.session.rescheduled", recipients=recipients, session=instance)


@receiver(post_save, sender=SessionAttendance)
def _attendance_post(sender, instance: SessionAttendance, created: bool, **kwargs):
    if created:
        # notifica marcación (opcional)
        recipients = _default_recipients_session(instance.session)
        notify_session_event("pda.session.attendance.created", recipients=recipients, session=instance.session)
