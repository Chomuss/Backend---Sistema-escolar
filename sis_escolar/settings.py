# settings.py — limpio y ordenado

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

# =====================================================
# Carga de variables de entorno
# =====================================================
load_dotenv()

# =====================================================
# Paths / Base
# =====================================================
BASE_DIR = Path(__file__).resolve().parent.parent

# =====================================================
# Debug / Secret / Hosts
# =====================================================
DEBUG = os.getenv("DEBUG", "1") == "1"

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-" + secrets.token_urlsafe(50)
    else:
        raise RuntimeError("SECRET_KEY vacío en producción")

ALLOWED_HOSTS = [h for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

# =====================================================
# Aplicaciones
# =====================================================
INSTALLED_APPS = [
    # Core Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Terceros
    "corsheaders",
    "rest_framework",
    "django_filters",
    "django_celery_beat",
    "django_celery_results",
    "guardian",

    # Apps propias
    "usuarios",
    "academico",
    "horarios",
    "asistencia",
    "evaluaciones",
    "mensajeria",
    "notificaciones",
    "salas",
    "inventario",
    "observaciones",
    "pda",
]

# =====================================================
# Middleware
# =====================================================
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",           # debe ir arriba
    "crum.CurrentRequestUserMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# =====================================================
# URLs / WSGI
# =====================================================
ROOT_URLCONF = "sis_escolar.urls"
WSGI_APPLICATION = "sis_escolar.wsgi.application"

# =====================================================
# Templates
# =====================================================
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# =====================================================
# Base de datos (DEV por defecto)
# =====================================================
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# =====================================================
# Autenticación / Usuarios
# =====================================================
AUTH_USER_MODEL = "usuarios.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

AUTHENTICATION_BACKENDS = (
    "django.contrib.auth.backends.ModelBackend",
    "guardian.backends.ObjectPermissionBackend",
)
ANONYMOUS_USER_NAME = None

# =====================================================
# i18n / TZ
# =====================================================
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# =====================================================
# Archivos estáticos / media
# =====================================================
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# =====================================================
# Django REST Framework
# =====================================================
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%S%z",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "SchoolMS API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# =====================================================
# CORS / CSRF
# =====================================================
if DEBUG:
    CORS_ALLOW_ALL_ORIGINS = True
else:
    CORS_ALLOW_ALL_ORIGINS = False
    CORS_ALLOWED_ORIGINS = [o for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o]

CSRF_TRUSTED_ORIGINS = [o for o in os.getenv("CSRF_TRUSTED_ORIGINS", "http://localhost,http://127.0.0.1").split(",") if o]

# =====================================================
# Email
# =====================================================
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "no-reply@sis-escolar.local"

# =====================================================
# Config de Notificaciones (dominio)
# =====================================================
NOTIF_DEFAULT_CHANNELS = ["WEB"]
NOTIF_BACKENDS = {
    "WEB": "notificaciones.backends.web_backend.WebBackend",
    "EML": "notificaciones.backends.email_backend.EmailBackend",
    "PSH": "notificaciones.backends.push_backend.PushBackend",
    "SMS": "notificaciones.backends.sms_backend.SMSBackend",
}
NOTIF_SILENT_HOURS = {"start": 22, "end": 7}

# =====================================================
# Integración entre apps (dominio)
# =====================================================
ROOM_MODEL = "salas.Room"

INVENTORY_ROLES = {
    "staff_groups": ("inventario", "bodega", "ti"),
    "requester_groups": ("docentes", "profesores"),
    "manager_perms": ("inventario.manage",),
}

OBS_STUDENT_MODEL = "academico.Student"
OBS_COURSE_MODEL = "academico.Course"

PDA_POLICIES = {
    "PDA_MANAGER_GROUPS": ("pda", "utp", "direccion"),
    "ALLOW_GUARDIAN_READ": False,
}

ACADEMICO_STUDENT_MODEL = "academico.Student"
ACADEMICO_COURSE_MODEL = "academico.Course"

# =====================================================
# Logging
# =====================================================
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
        "simple": {"format": "[{levelname}] {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},  # usa "DEBUG" si necesitas ver SQL
        "notificaciones": {"level": "INFO"},
        "mensajeria": {"level": "INFO"},
    },
}

# =====================================================
# Seguridad extra en producción
# =====================================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# =====================================================
# Celery
# =====================================================
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = "django-db"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "America/Santiago"

CELERY_BEAT_SCHEDULE = {
    "asistencia_tareas_automaticas": {
        "task": "asistencia.tareas_automaticas",
        "schedule": 86400,  # cada 24 horas
    },
}
