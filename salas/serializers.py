from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .models import (
    Building,
    Room,
    RoomClosure,
    RoomEquipment,
    RoomFeature,
    RoomPhoto,
    RoomReservation,
)
from .services.availability import calendar
from .validators import (
    validate_reservation_data,
    validate_time_range,
)


# =========================
# Helpers
# =========================
def _abs_url(request, path: str | None) -> str | None:
    if not path:
        return None
    try:
        return request.build_absolute_uri(path)
    except Exception:
        return path

def _course_qs():
    # Import lazy para evitar dependencias duras en import-time
    try:
        from academico.models import Course
        return Course.objects.all()
    except Exception:
        return None


# =========================
# Catálogos / básicos
# =========================
class BuildingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Building
        fields = ["id", "code", "name", "address", "notes", "active", "created_at", "updated_at"]


class RoomFeatureSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoomFeature
        fields = ["id", "name", "slug", "description", "active", "created_at", "updated_at"]


class RoomEquipmentSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = RoomEquipment
        fields = ["id", "room", "kind", "kind_label", "label", "quantity", "is_fixed", "serial_number", "notes", "created_at", "updated_at"]


class RoomPhotoSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = RoomPhoto
        fields = ["id", "room", "image_url", "title", "uploaded_by", "uploaded_by_name", "created_at"]

    def get_image_url(self, obj: RoomPhoto) -> str | None:
        req = self.context.get("request")
        return _abs_url(req, obj.image.url) if obj.image else None

    def get_uploaded_by_name(self, obj: RoomPhoto) -> str | None:
        u = obj.uploaded_by
        return (u.get_full_name() or u.username) if u else None


# =========================
# Salas
# =========================
class RoomReadSerializer(serializers.ModelSerializer):
    building_name = serializers.CharField(source="building.name", read_only=True)
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    state_label = serializers.CharField(source="get_state_display", read_only=True)
    seating_layout_label = serializers.CharField(source="get_seating_layout_display", read_only=True)
    access_policy_label = serializers.CharField(source="get_access_policy_display", read_only=True)
    features = RoomFeatureSerializer(many=True, read_only=True)
    equipment = RoomEquipmentSerializer(many=True, read_only=True)
    photos = RoomPhotoSerializer(many=True, read_only=True)

    class Meta:
        model = Room
        fields = [
            "id", "building", "building_name", "code", "name",
            "type", "type_label", "state", "state_label",
            "floor", "capacity", "seating_layout", "seating_layout_label",
            "wheelchair_access", "access_policy", "access_policy_label",
            "is_active", "notes",
            "features", "equipment", "photos",
            "created_at", "updated_at",
        ]


class RoomWriteSerializer(serializers.ModelSerializer):
    feature_ids = serializers.ListField(child=serializers.IntegerField(), write_only=True, required=False, help_text="IDs de características a asignar")

    class Meta:
        model = Room
        fields = [
            "id", "building", "code", "name", "type", "state",
            "floor", "capacity", "seating_layout", "wheelchair_access",
            "access_policy", "is_active", "notes",
            "feature_ids",
        ]

    def validate(self, attrs):
        cap = attrs.get("capacity", getattr(self.instance, "capacity", None))
        if cap is not None and int(cap) <= 0:
            raise serializers.ValidationError("La capacidad debe ser positiva.")
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Room:
        feature_ids = validated_data.pop("feature_ids", None)
        room = super().create(validated_data)
        if feature_ids:
            feats = RoomFeature.objects.filter(id__in=set(feature_ids))
            room.features.set(feats)
        return room

    def update(self, instance: Room, validated_data: dict[str, Any]) -> Room:
        feature_ids = validated_data.pop("feature_ids", None)
        room = super().update(instance, validated_data)
        if feature_ids is not None:
            feats = RoomFeature.objects.filter(id__in=set(feature_ids))
            room.features.set(feats)
        return room


# =========================
# Cierres / indisponibilidad
# =========================
class RoomClosureSerializer(serializers.ModelSerializer):
    room_label = serializers.CharField(source="room.short_label", read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = RoomClosure
        fields = [
            "id", "room", "room_label", "reason", "reason_label", "title", "description",
            "start", "end", "created_by", "created_at", "updated_at",
        ]

    def validate(self, attrs):
        start = attrs.get("start", getattr(self.instance, "start", None))
        end = attrs.get("end", getattr(self.instance, "end", None))
        validate_time_range(start, end)
        return attrs


# =========================
# Reservas
# =========================
class ReservationReadSerializer(serializers.ModelSerializer):
    room_label = serializers.CharField(source="room.short_label", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    purpose_label = serializers.CharField(source="get_purpose_display", read_only=True)
    teacher_name = serializers.SerializerMethodField()
    course_label = serializers.SerializerMethodField()
    requested_by_name = serializers.SerializerMethodField()
    requested_features = RoomFeatureSerializer(many=True, read_only=True)

    class Meta:
        model = RoomReservation
        fields = [
            "id", "room", "room_label",
            "course", "course_label", "teacher", "teacher_name",
            "requested_by", "requested_by_name",
            "purpose", "purpose_label", "source",
            "title", "description",
            "start", "end",
            "status", "status_label", "approved_by", "approved_at",
            "checkin_at", "checkout_at",
            "expected_attendance",
            "requested_features",
            "students_snapshot",
            "created_at", "updated_at",
        ]

    def get_teacher_name(self, obj: RoomReservation) -> str | None:
        u = obj.teacher
        return (u.get_full_name() or u.username) if u else None

    def get_course_label(self, obj: RoomReservation) -> str | None:
        return str(obj.course) if obj.course_id else None

    def get_requested_by_name(self, obj: RoomReservation) -> str | None:
        u = obj.requested_by
        return (u.get_full_name() or u.username) if u else None


class ReservationWriteSerializer(serializers.ModelSerializer):
    requested_feature_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = RoomReservation
        fields = [
            "id", "room", "course", "teacher",
            "requested_by", "purpose", "source",
            "title", "description",
            "start", "end",
            "status",  # opcional: normalmente lo setea la lógica (PENDING/APPROVED)
            "expected_attendance",
            "requested_feature_ids",
            "students_snapshot",
        ]

    def validate(self, attrs):
        # Datos base
        room = attrs.get("room", getattr(self.instance, "room", None))
        start = attrs.get("start", getattr(self.instance, "start", None))
        end = attrs.get("end", getattr(self.instance, "end", None))
        expected_attendance = attrs.get("expected_attendance", getattr(self.instance, "expected_attendance", None))
        requested_feature_ids = self.initial_data.get("requested_feature_ids") or []

        # Usuario actor (requester)
        request = self.context.get("request")
        actor = getattr(request, "user", None)

        # Validaciones integrales
        validate_reservation_data(
            user=actor,
            room=room,
            start=start,
            end=end,
            expected_attendance=expected_attendance,
            requested_features=requested_feature_ids,
            ignore_reservation_id=getattr(self.instance, "id", None),
        )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> RoomReservation:
        feature_ids = validated_data.pop("requested_feature_ids", None)
        obj = super().create(validated_data)
        if feature_ids:
            feats = RoomFeature.objects.filter(id__in=set(feature_ids))
            obj.requested_features.set(feats)
        return obj

    def update(self, instance: RoomReservation, validated_data: dict[str, Any]) -> RoomReservation:
        feature_ids = validated_data.pop("requested_feature_ids", None)
        obj = super().update(instance, validated_data)
        if feature_ids is not None:
            feats = RoomFeature.objects.filter(id__in=set(feature_ids))
            obj.requested_features.set(feats)
        return obj


# =========================
# Extras para UI
# =========================
class RoomCalendarSerializer(serializers.Serializer):
    """
    Devuelve el 'calendario' de una sala en un rango.
    """
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()

    def to_representation(self, instance: Room) -> Any:
        start = self.validated_data.get("start")
        end = self.validated_data.get("end")
        items = calendar(instance, start, end)
        # JSON-friendly
        return [
            {
                **it,
                "start": it["start"].isoformat(),
                "end": it["end"].isoformat(),
            } for it in items
        ]
