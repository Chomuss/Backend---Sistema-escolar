from django.apps import AppConfig


class PdaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pda"

    def ready(self):
        from . import signals  # noqa: F401
