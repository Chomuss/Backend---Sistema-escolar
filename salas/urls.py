from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BuildingViewSet,
    RoomClosureViewSet,
    RoomEquipmentViewSet,
    RoomFeatureViewSet,
    RoomReservationViewSet,
    RoomViewSet,
)

router = DefaultRouter()
router.register(r"buildings", BuildingViewSet, basename="buildings")
router.register(r"features", RoomFeatureViewSet, basename="room-features")
router.register(r"rooms", RoomViewSet, basename="rooms")
router.register(r"equipment", RoomEquipmentViewSet, basename="room-equipment")
router.register(r"closures", RoomClosureViewSet, basename="room-closures")
router.register(r"reservations", RoomReservationViewSet, basename="room-reservations")

urlpatterns = [
    path("", include(router.urls)),
]
