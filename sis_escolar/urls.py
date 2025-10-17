from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.generic import RedirectView


def healthcheck(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),

    # Raíz -> redirige a /api/
    path("", RedirectView.as_view(url="/api/", permanent=False)),

    # Índice API simple
    path("api/", lambda r: JsonResponse({
        "usuarios": "/api/usuarios/",
        "academico": "/api/academico/",
        "horarios": "/api/horarios/",
        "asistencia": "/api/asistencia/",
        "evaluaciones": "/api/evaluaciones/",
        "mensajeria": "/api/mensajeria/",
        "notificaciones": "/api/notificaciones/",
        "salas": "/api/salas/",
        "inventario": "/api/inventario/",
        "observaciones": "/api/observaciones/",
        "pda": "/api/pda/",
        "auth_browsable_api": "/api/auth/",
        "healthcheck": "/health/",
    })),

    # Apps
    path("api/usuarios/", include("usuarios.urls")),
    path("api/academico/", include("academico.urls")),
    path("api/horarios/", include("horarios.urls")),
    path("api/asistencia/", include("asistencia.urls")),
    path("api/evaluaciones/", include("evaluaciones.urls")),
    path("api/mensajeria/", include("mensajeria.urls")),
    path("api/notificaciones/", include("notificaciones.urls")),
    path("api/salas/", include("salas.urls")),
    path("api/inventario/", include("inventario.urls")),
    path("api/observaciones/", include("observaciones.urls")),
    path("api/pda/", include("pda.urls")),


    # DRF browsable API auth (login/logout)
    path("api/auth/", include("rest_framework.urls")),

    # Healthcheck
    path("health/", healthcheck),
]

# Archivos estáticos y media en desarrollo
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=getattr(settings, "STATIC_ROOT", None))
