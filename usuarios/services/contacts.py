# apps/usuarios/services/contacts.py
from __future__ import annotations

import re

DEFAULT_COUNTRY = "CL"  # Chile

def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    return email.strip().lower() or None

def _digits(s: str) -> str:
    return "".join(ch for ch in s if ch.isdigit())

def normalize_phone(raw: str | None, country: str = DEFAULT_COUNTRY) -> str:
    """
    Normaliza un teléfono a un formato internacional básico.
    - Sin dependencias externas (no usa phonenumbers).
    - Para Chile (CL): si recibe 9 dígitos, asume móvil y antepone +56.
    - Si recibe 8 dígitos, asume fijo y antepone +56.
    - Si ya trae código país "56..." lo adapta a "+56...".
    - Si trae +<código>... lo respeta.
    """
    if not raw:
        return ""
    s = raw.strip()
    if s.startswith("+"):
        # Ya es internacional: deja solo dígitos tras el + (salvo +)
        return "+" + _digits(s)
    d = _digits(s)
    if not d:
        return ""
    if country == "CL":
        # Móvil 9 dígitos o fijo 8 dígitos
        if len(d) in (8, 9):
            return "+56" + d
        if len(d) == 11 and d.startswith("56"):
            return "+" + d
    # fallback genérico
    if len(d) > 10 and not d.startswith("0"):
        return "+" + d
    return d  # último recurso (nacional sin +)

def format_rut(raw: str | None) -> str:
    """
    Formatea RUT simple: elimina puntos/espacios, DV en mayúscula.
    No calcula/verifica DV; sólo normaliza estilo '12345678-9' o '12345678-K'.
    """
    if not raw:
        return ""
    s = re.sub(r"[.\s]", "", raw).upper()
    # si no tiene guión, intenta insertarlo al final
    if "-" not in s:
        if len(s) >= 2:
            return s[:-1] + "-" + s[-1]
        return s
    return s
