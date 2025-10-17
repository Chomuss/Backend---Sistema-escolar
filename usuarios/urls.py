from __future__ import annotations

from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ChangePasswordView, PublicUserViewSet, UserViewSet
from .views_roles import RoleViewSet

router = DefaultRouter()
router.register(r"users", UserViewSet, basename="users")
router.register(r"public", PublicUserViewSet, basename="public-users")  # opcional
router.register(r"roles", RoleViewSet, basename="roles")

urlpatterns = [
    path("", include(router.urls)),
    path("me/change-password/", ChangePasswordView.as_view(), name="me-change-password"),
    path("health/", lambda r: JsonResponse({"usuarios": "ok"})),
]

