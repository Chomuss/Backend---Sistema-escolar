from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model, password_validation
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

User = get_user_model()


# ======================================================
# LOGIN
# ======================================================
class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True)
    password = serializers.CharField(required=True, write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        username = attrs.get("username")
        password = attrs.get("password")

        if not username or not password:
            raise serializers.ValidationError(_("Debe ingresar nombre de usuario y contraseña."))

        return attrs


# ======================================================
# VERIFICACIÓN DE CUENTA
# ======================================================
class VerifyAccountSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=True)
    token = serializers.CharField(required=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs["token"].strip():
            raise serializers.ValidationError({"token": _("Token no puede estar vacío.")})
        return attrs


# ======================================================
# ENVÍO DE CORREOS (VERIFICACIÓN / RESET)
# ======================================================
class EmailActionSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if not User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(_("No existe ningún usuario con ese correo."))
        return value


# ======================================================
# RESET DE CONTRASEÑA
# ======================================================
class PasswordResetSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=True)
    token = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)

    def validate_new_password(self, value: str) -> str:
        password_validation.validate_password(value)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs["token"].strip():
            raise serializers.ValidationError({"token": _("Token no puede estar vacío.")})
        return attrs
