# apps/usuarios/validators.py
from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

# ---------------------------
# Username
# ---------------------------
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,150}$")

def validate_username(value: str) -> None:
    if not _USERNAME_RE.match(value or ""):
        raise ValidationError(
            _("El nombre de usuario debe tener entre 3 y 150 caracteres y solo puede contener letras, números, '.', '_' o '-'")
        )

def validate_unique_email_case_insensitive(email: str | None, *, instance_id: int | None = None) -> None:
    """
    Garantiza unicidad de email sin distinguir mayúsculas/minúsculas.
    Úsalo en serializers/forms. 'instance_id' para excluir el propio registro.
    """
    if not email:
        return
    User = get_user_model()
    qs = User.objects.all()
    if instance_id:
        qs = qs.exclude(pk=instance_id)
    if qs.filter(email__iexact=email.strip().lower()).exists():
        raise ValidationError(_("Ya existe un usuario con este email."))

# ---------------------------
# RUT (Chile) - verificador
# ---------------------------
def _rut_clean(rut: str) -> str:
    return re.sub(r"[.\s]", "", rut or "").upper()

def validate_rut_dv(rut: str | None) -> None:
    """
    Valida dígito verificador del RUT. Acepta formatos con/ sin puntos.
    Formato esperado final: NNNNNNNN-D (D puede ser número o 'K').
    """
    if not rut:
        return
    s = _rut_clean(rut)
    if "-" not in s or len(s) < 3:
        raise ValidationError(_("RUT inválido. Use formato 12345678-9 o 12.345.678-9"))
    cuerpo, dv = s.split("-")
    if not cuerpo.isdigit():
        raise ValidationError(_("RUT inválido: la parte numérica contiene caracteres no permitidos."))
    # Cálculo DV
    factores = [2, 3, 4, 5, 6, 7]
    suma = 0
    f_idx = 0
    for d in reversed(cuerpo):
        suma += int(d) * factores[f_idx]
        f_idx = (f_idx + 1) % len(factores)
    resto = 11 - (suma % 11)
    dv_calc = "0" if resto == 11 else "K" if resto == 10 else str(resto)
    if dv != dv_calc:
        raise ValidationError(_("RUT inválido: dígito verificador no coincide."))

# ---------------------------
# Avatar / Imagen
# ---------------------------
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2MB

def validate_avatar_file(f) -> None:
    """
    Valida content-type y tamaño de avatar.
    Úsalo en serializers antes de asignar el archivo.
    """
    if not f:
        return
    ctype = getattr(f, "content_type", None)
    size = getattr(f, "size", None)
    if ctype and ctype not in ALLOWED_IMAGE_TYPES:
        raise ValidationError(_("Formato de imagen no permitido (use JPG, PNG o WebP)."))
    if size is not None and size > MAX_AVATAR_SIZE:
        raise ValidationError(_("El avatar supera el tamaño máximo permitido (2MB)."))

__all__ = [
    "validate_username",
    "validate_unique_email_case_insensitive",
    "validate_rut_dv",
    "validate_avatar_file",
]
