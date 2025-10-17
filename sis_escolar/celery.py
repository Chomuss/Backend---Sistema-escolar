
import os

from celery import Celery
from django.conf import settings

# -------------------------------------------------
# Nombre del proyecto base (ajusta según tu estructura)
# -------------------------------------------------
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sis_escolar.settings")

# Crea la aplicación Celery
app = Celery("sis_escolar")

# Carga configuración desde Django (usa prefijo CELERY_)
app.config_from_object("django.conf:settings", namespace="CELERY")

# Descubre automáticamente tareas definidas en tasks.py de cada app
app.autodiscover_tasks(lambda: settings.INSTALLED_APPS)


@app.task(bind=True)
def debug_task(self):
    """Tarea de prueba básica."""
    print(f"Ejecutando tarea Celery OK: {self.request!r}")
