# apps/usuarios/models.py
from __future__ import annotations

from datetime import date

from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from .choices import (
    AccountStatus,
    ContactPref,
    Gender,
    MaritalStatus,
    StaffArea,
)


# ======================================================
# Base
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Usuario
# ======================================================
_phone_validator = RegexValidator(
    regex=r"^[0-9+\-\s()]{6,20}$",
    message="Ingrese un teléfono válido (6–20 caracteres, dígitos, +, -, espacios, paréntesis).",
)

_rut_validator = RegexValidator(
    regex=r"^[0-9]{1,3}(?:\.[0-9]{3}){0,2}-[0-9Kk]$|^[0-9]{7,9}-[0-9Kk]$",
    message="RUT/ID inválido. Ejemplo: 12.345.678-9",
)


def avatar_upload_to(instance: User, filename: str) -> str:
    ts = timezone.localtime()
    return f"usuarios/{instance.id or 'new'}/{ts:%Y/%m}/{filename}"


class User(AbstractUser):
    """
    Usuario institucional unificado.
    Extiende el modelo de Django con campos personales y segmentación funcional.
    """

    # Identificación
    rut = models.CharField(
        "RUT/ID", max_length=20, unique=True, null=True, blank=True, validators=[_rut_validator],
        help_text="RUT/ID con dígito verificador. Ejemplo: 12.345.678-9",
    )

    # Datos personales
    gender = models.CharField("Género", max_length=2, choices=Gender.choices, default=Gender.NOT_SPECIFIED)
    marital_status = models.CharField("Estado civil", max_length=2, choices=MaritalStatus.choices, default=MaritalStatus.NOT_SPECIFIED)
    date_of_birth = models.DateField("Fecha de nacimiento", null=True, blank=True)

    # Contacto
    phone = models.CharField("Teléfono", max_length=30, blank=True, default="", validators=[_phone_validator])
    alt_phone = models.CharField("Teléfono alternativo", max_length=30, blank=True, default="", validators=[_phone_validator])
    contact_pref = models.CharField("Preferencia de contacto", max_length=3, choices=ContactPref.choices, default=ContactPref.ANY)

    # Presentación
    avatar = models.ImageField("Avatar", upload_to=avatar_upload_to, null=True, blank=True)
    bio = models.TextField("Bio", blank=True, default="")
    language = models.CharField("Idioma preferido", max_length=10, blank=True, default="es-cl")
    timezone = models.CharField("Zona horaria", max_length=40, blank=True, default="America/Santiago")

    # Segmentación rápida
    is_guardian = models.BooleanField("Es apoderado/tutor", default=False)
    is_teacher = models.BooleanField("Es docente", default=False)
    is_staff_aux = models.BooleanField("Personal no-docente", default=False)
    staff_area = models.CharField("Área de trabajo", max_length=3, choices=StaffArea.choices, default=StaffArea.NONE)

    # Estado de cuenta
    account_status = models.CharField("Estado de cuenta", max_length=3, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    must_change_password = models.BooleanField("Debe cambiar contraseña", default=False)
    is_verified = models.BooleanField("Cuenta verificada", default=False)

    class Meta:
        db_table = "usr_user"
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ("username",)
        indexes = [
            models.Index(fields=["username"], name="ix_usr_username"),
            models.Index(fields=["email"], name="ix_usr_email"),
            models.Index(fields=["rut"], name="ix_usr_rut"),
            models.Index(fields=["is_guardian", "is_teacher", "is_staff_aux"], name="ix_usr_roles"),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(date_of_birth__lte=date.today()) | models.Q(date_of_birth__isnull=True),
                name="ck_usr_birth_not_future",
            ),
        ]

    @property
    def full_name_or_username(self) -> str:
        full = self.get_full_name().strip()
        return full or self.username

    def __str__(self) -> str:
        return self.full_name_or_username


# ======================================================
# Perfil
# ======================================================
class Profile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    address = models.CharField("Dirección", max_length=255, blank=True)
    emergency_contact = models.CharField("Contacto de emergencia", max_length=100, blank=True)
    birth_city = models.CharField("Ciudad de nacimiento", max_length=100, blank=True)
    notes = models.TextField("Notas adicionales", blank=True, default="")

    class Meta:
        db_table = "usr_profile"
        verbose_name = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuario"

    def __str__(self):
        return f"Perfil de {self.user.username}"


# ======================================================
# Auditoría
# ======================================================
class AuditLog(TimeStampedModel):
    ACTIONS = [
        ("LOGIN", "Inicio de sesión"),
        ("LOGOUT", "Cierre de sesión"),
        ("CREATE", "Creación"),
        ("UPDATE", "Actualización"),
        ("DELETE", "Eliminación"),
        ("RESET_PASS", "Restablecimiento de contraseña"),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="audit_logs")
    action = models.CharField("Acción", max_length=20, choices=ACTIONS)
    ip_address = models.GenericIPAddressField("IP", null=True, blank=True)
    user_agent = models.CharField("Navegador/Cliente", max_length=255, blank=True)
    extra = models.JSONField("Datos adicionales", null=True, blank=True, default=dict)

    class Meta:
        db_table = "usr_audit_log"
        verbose_name = "Registro de auditoría"
        verbose_name_plural = "Registros de auditoría"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.action} @ {self.created_at:%Y-%m-%d %H:%M}"
