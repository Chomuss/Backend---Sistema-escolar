from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ActionViewSet, FollowUpViewSet, ObservationViewSet

router = DefaultRouter()
router.register(r"observations", ObservationViewSet, basename="observations")
router.register(r"followups", FollowUpViewSet, basename="followups")
router.register(r"actions", ActionViewSet, basename="actions")

urlpatterns = [
    path("", include(router.urls)),
]
