from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ScheduleExceptionViewSet,
    TeacherAvailabilityViewSet,
    TimeBlockViewSet,
    WeeklySlotViewSet,
)

router = DefaultRouter()
router.register(r"time-blocks", TimeBlockViewSet, basename="time-blocks")
router.register(r"weekly-slots", WeeklySlotViewSet, basename="weekly-slots")
router.register(r"exceptions", ScheduleExceptionViewSet, basename="schedule-exceptions")
router.register(r"teacher-availability", TeacherAvailabilityViewSet, basename="teacher-availability")

urlpatterns = [
    path("", include(router.urls)),
]
