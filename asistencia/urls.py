# apps/asistencia/urls.py
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttendanceJustificationViewSet,
    AttendanceRecordViewSet,
    AttendanceSessionViewSet,
    AttendanceSummaryViewSet,
)

router = DefaultRouter()
router.register(r'sessions', AttendanceSessionViewSet, basename='attendance-sessions')
router.register(r'records', AttendanceRecordViewSet, basename='attendance-records')
router.register(r'justifications', AttendanceJustificationViewSet, basename='attendance-justifications')
router.register(r'summary', AttendanceSummaryViewSet, basename='attendance-summary')  # nuevo endpoint

urlpatterns = [
    path('', include(router.urls)),
]
