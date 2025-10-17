from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .choices import SubscriptionPref
from .models import DeliveryLog, Notification, Subscription, Template, Topic

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractUser as User  # type: ignore
else:
    User = get_user_model()


# -------- Topic --------
class TopicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Topic
        fields = ["id", "name", "slug", "created_at", "updated_at"]


# -------- DeliveryLog (read-only) --------
class DeliveryLogReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryLog
        fields = ["id", "backend", "outcome", "response_code", "response_body", "error", "latency_ms", "created_at"]
        read_only_fields = fields


# -------- Notification --------
class NotificationReadSerializer(serializers.ModelSerializer):
    recipient_id = serializers.IntegerField(source="recipient.id", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    read_state_label = serializers.CharField(source="get_read_state_display", read_only=True)
    logs = DeliveryLogReadSerializer(source="delivery_logs", many=True, read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id", "recipient_id", "event_key", "category",
            "channel", "channel_label", "status", "status_label",
            "severity", "severity_label", "priority", "priority_label",
            "subject_rendered", "body_rendered", "payload", "context",
            "read_state", "read_state_label", "read_at", "delivered_at",
            "eta", "created_at", "updated_at", "logs",
        ]
        read_only_fields = fields


class NotificationMarkReadSerializer(serializers.Serializer):
    read = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        notif: Notification = self.context["notification"]
        if self.validated_data.get("read", True):
            notif.mark_read()
        return {"ok": True}


# -------- Subscription --------
class SubscriptionReadSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    pref_label = serializers.CharField(source="get_pref_display", read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id", "user_id", "event_key", "channel", "channel_label",
            "pref", "pref_label", "quiet_policy", "muted_until",
            "topic", "extra", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "user_id", "created_at", "updated_at"]


class SubscriptionWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = ["event_key", "channel", "pref", "quiet_policy", "muted_until", "topic", "extra"]

    def create(self, validated_data):
        user = self.context["request"].user
        sub, _ = Subscription.objects.update_or_create(
            user=user,
            event_key=validated_data["event_key"],
            channel=validated_data["channel"],
            topic=validated_data.get("topic"),
            defaults={
                "pref": validated_data.get("pref", SubscriptionPref.ENABLED),
                "quiet_policy": validated_data.get("quiet_policy"),
                "muted_until": validated_data.get("muted_until"),
                "extra": validated_data.get("extra", {}),
            },
        )
        return sub

    def update(self, instance, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save()
        return instance


# -------- Template (admin) --------
class TemplateReadSerializer(serializers.ModelSerializer):
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    fmt_label = serializers.CharField(source="get_fmt_display", read_only=True)

    class Meta:
        model = Template
        fields = [
            "id", "event_key", "category", "channel", "channel_label",
            "locale", "version", "active", "subject", "body", "fmt",
            "fmt_label", "variables_declared", "meta",
            "created_at", "updated_at",
        ]


class TemplateWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Template
        fields = [
            "event_key", "category", "channel", "locale", "version",
            "active", "subject", "body", "fmt", "variables_declared", "meta",
        ]
