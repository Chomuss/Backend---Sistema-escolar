# apps/usuarios/serializers.py
from __future__ import annotations

from typing import Any

from django.contrib.auth import password_validation
from django.contrib.auth.models import Group
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .models import User


# =========================
# Helpers
# =========================
def _abs_url(request, path: str | None) -> str | None:
    if not path:
        return None
    try:
        return request.build_absolute_uri(path)
    except Exception:
        return path


def _normalize_email(email: str | None) -> str | None:
    return (email or "").strip().lower() or None


# =========================
# Serializers públicos
# =========================
class PublicUserSerializer(serializers.ModelSerializer):
    """
    Perfil público (seguro) para referencias externas.
    """
    display_name = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "display_name", "avatar_url", "is_teacher", "is_guardian", "staff_area"]

    def get_display_name(self, obj: User) -> str:
        return obj.get_full_name() or obj.username

    def get_avatar_url(self, obj: User) -> str | None:
        req = self.context.get("request")
        return _abs_url(req, obj.avatar.url) if obj.avatar else None


# =========================
# Lectura detallada (admin)
# =========================
class UserReadSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()
    gender_label = serializers.CharField(source="get_gender_display", read_only=True)
    marital_status_label = serializers.CharField(source="get_marital_status_display", read_only=True)
    contact_pref_label = serializers.CharField(source="get_contact_pref_display", read_only=True)
    staff_area_label = serializers.CharField(source="get_staff_area_display", read_only=True)
    account_status_label = serializers.CharField(source="get_account_status_display", read_only=True)
    groups = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)

    class Meta:
        model = User
        read_only_fields = (
            "last_login", "date_joined", "is_superuser", "user_permissions",
        )
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "rut", "gender", "gender_label", "marital_status", "marital_status_label",
            "date_of_birth",
            "phone", "alt_phone", "contact_pref", "contact_pref_label",
            "language", "timezone", "bio",
            "avatar_url",
            "is_active", "is_staff", "is_superuser",
            "is_teacher", "is_guardian", "is_staff_aux", "staff_area", "staff_area_label",
            "account_status", "account_status_label",
            "groups",
            "last_login", "date_joined",
        ]

    def get_avatar_url(self, obj: User) -> str | None:
        req = self.context.get("request")
        return _abs_url(req, obj.avatar.url) if obj.avatar else None


# =========================
# Escritura (admin)
# =========================
class UserWriteSerializer(serializers.ModelSerializer):
    """
    Creación/edición por administradores.
    - Soporta password (opcional en update).
    - Maneja groups por nombres (más práctico que IDs).
    """
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)
    group_names = serializers.ListField(
        child=serializers.CharField(),
        write_only=True,
        required=False,
        help_text="Lista de nombres de grupos a asignar.",
    )

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "password",
            "first_name", "last_name", "rut",
            "gender", "marital_status", "date_of_birth",
            "phone", "alt_phone", "contact_pref",
            "language", "timezone", "bio",
            "is_active", "is_staff",
            "is_teacher", "is_guardian", "is_staff_aux", "staff_area",
            "account_status",
            "group_names",
        ]

    # ---- Validaciones ----
    def validate_email(self, value: str) -> str | None:
        value = _normalize_email(value)
        if not value:
            return None
        qs = User.objects.all()
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.filter(email__iexact=value).exists():
            raise serializers.ValidationError(_("Ya existe un usuario con este email."))
        return value

    def validate_password(self, value: str) -> str:
        # Valida con las políticas de Django
        user = self.instance or User(username=self.initial_data.get("username", ""))
        password_validation.validate_password(value, user=user)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # Normaliza email
        if "email" in attrs:
            attrs["email"] = _normalize_email(attrs["email"])
        return attrs

    # ---- Persistencia ----
    def create(self, validated_data: dict[str, Any]) -> User:
        group_names = validated_data.pop("group_names", [])
        password = validated_data.pop("password", None)

        # Username obligatorio (si no lo mandan, intenta derivarlo del email)
        if not validated_data.get("username"):
            email = validated_data.get("email")
            if email:
                validated_data["username"] = email.split("@")[0]
            else:
                raise serializers.ValidationError({"username": _("Username es obligatorio si no se entrega email.")})

        user = User.objects.create(**validated_data)

        if password:
            password_validation.validate_password(password, user=user)
            user.set_password(password)
            user.save(update_fields=["password"])

        if group_names:
            groups = list(Group.objects.filter(name__in=group_names))
            user.groups.set(groups)

        return user

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        group_names = validated_data.pop("group_names", None)
        password = validated_data.pop("password", None)

        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save()

        if password:
            password_validation.validate_password(password, user=instance)
            instance.set_password(password)
            instance.save(update_fields=["password"])

        if group_names is not None:
            groups = list(Group.objects.filter(name__in=group_names))
            instance.groups.set(groups)

        return instance


# =========================
# Auto-edición (me/)
# =========================
class SelfUpdateSerializer(serializers.ModelSerializer):
    """
    Edición limitada por el propio usuario.
    """
    avatar = serializers.ImageField(write_only=True, required=False)

    class Meta:
        model = User
        fields = [
            "first_name", "last_name",
            "phone", "alt_phone", "contact_pref",
            "language", "timezone", "bio",
            "avatar",
        ]

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        avatar = validated_data.pop("avatar", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if avatar is not None:
            instance.avatar = avatar
        instance.save()
        return instance


class PasswordChangeSerializer(serializers.Serializer):
    """
    Cambio de contraseña por el propio usuario.
    """
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        user: User = self.context["request"].user
        old = attrs.get("old_password") or ""
        new = attrs.get("new_password") or ""
        if not user.check_password(old):
            raise serializers.ValidationError({"old_password": _("La contraseña actual no es correcta.")})
        password_validation.validate_password(new, user=user)
        return attrs

    def save(self, **kwargs) -> dict[str, Any]:
        user: User = self.context["request"].user
        new = self.validated_data["new_password"]
        user.set_password(new)
        user.save(update_fields=["password"])
        return {"ok": True}


# =========================
# Listado ligero (admin/búsqueda)
# =========================
class UserListSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "display_name", "is_active", "is_teacher", "is_guardian", "staff_area"]

    def get_display_name(self, obj: User) -> str:
        return obj.get_full_name() or obj.username

