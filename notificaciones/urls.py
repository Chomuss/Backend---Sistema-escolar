from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import NotificationViewSet, SubscriptionViewSet, TemplateViewSet

router = DefaultRouter()
router.register(r"notifications", NotificationViewSet, basename="notifications")
router.register(r"subscriptions", SubscriptionViewSet, basename="subscriptions")
router.register(r"templates", TemplateViewSet, basename="templates")

urlpatterns = [
    path("", include(router.urls)),
]
