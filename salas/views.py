from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .filters import ClosureFilter, ReservationFilter, RoomFilter
from .models import (
    Building,
    Room,
    RoomClosure,
    RoomEquipment,
    RoomFeature,
    RoomPhoto,
    RoomReservation,
)
from .permissions import CanManageRooms, CanReserveRooms, IsAuthenticatedAndActive
from .serializers import (
    BuildingSerializer,
    ReservationReadSerializer,
    ReservationWriteSerializer,
    RoomCalendarSerializer,
    RoomClosureSerializer,
    RoomEquipmentSerializer,
    RoomFeatureSerializer,
    RoomPhotoSerializer,
    RoomReadSerializer,
    RoomWriteSerializer,
)
from .services import (
    approve_reservation,
    cancel_reservation,
    check_in,
    check_out,
    export_reservations_csv,
    export_room_ics,
    find_free_rooms,
    occupancy_now,
    reject_reservation,
    room_is_free,
)
from .validators import validate_time_range


# =========================
# Helpers comunes
# =========================
def _parse_dt(param_value: str | None) -> str | None:
    """Solo valida presencia; conversión real la hace DRF field para consistencia."""
    return (param_value or "").strip() or None

def _parse_dt_or_400(request, key: str):
    value = _parse_dt(request.query_params.get(key))
    if not value:
        raise ValidationError({key: _("Parámetro requerido")})
    # Usa DRF para validar/parsear ISO-8601
    f = serializers.DateTimeField()
    return f.run_validation(value)


# =========================
# Building
# =========================
class BuildingViewSet(viewsets.ModelViewSet):
    queryset = Building.objects.all().order_by("code")
    serializer_class = BuildingSerializer
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]


# =========================
# RoomFeature
# =========================
class RoomFeatureViewSet(viewsets.ModelViewSet):
    queryset = RoomFeature.objects.all().order_by("name")
    serializer_class = RoomFeatureSerializer
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]


# =========================
# Room + photos + availability + exports
# =========================
class RoomViewSet(viewsets.ModelViewSet):
    queryset = Room.objects.select_related("building").prefetch_related("features", "equipment", "photos")
    filterset_class = RoomFilter
    search_fields = ("code", "name", "building__code", "building__name")
    ordering_fields = ("building__code", "code", "capacity", "type", "state")
    permission_classes = [IsAuthenticatedAndActive]

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return RoomWriteSerializer
        return RoomReadSerializer

    def get_permissions(self):
        if self.request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]

    # --- Disponibilidad rápida ---
    @action(detail=True, methods=["get"], url_path="availability")
    def availability(self, request, pk=None):
        """
        GET /rooms/{id}/availability/?start=...&end=...
        """
        room = self.get_object()
        start = _parse_dt_or_400(request, "start")
        end = _parse_dt_or_400(request, "end")
        validate_time_range(start, end)
        free = room_is_free(room, start=start, end=end)
        return Response({"room": room.id, "free": bool(free), "start": start, "end": end})

    # --- Sugerencias de salas libres ---
    @action(detail=False, methods=["get"], url_path="suggest")
    def suggest(self, request):
        """
        GET /rooms/suggest/?start=...&end=...&capacity_min=&features=1,2&building=&types=CLS,LPC&limit=10
        """
        start = _parse_dt_or_400(request, "start")
        end = _parse_dt_or_400(request, "end")
        capacity_min = request.query_params.get("capacity_min")
        building_id = request.query_params.get("building")
        types = request.query_params.get("types")
        features = request.query_params.get("features")
        limit = int(request.query_params.get("limit") or 10)

        def parse_csv_ints(s: str | None) -> list[int]:
            if not s:
                return []
            return [int(x) for x in s.split(",") if x.strip().isdigit()]

        def parse_csv(s: str | None) -> list[str]:
            if not s:
                return []
            return [x.strip() for x in s.split(",") if x.strip()]

        rooms = find_free_rooms(
            start=start, end=end,
            capacity_min=int(capacity_min) if (capacity_min and capacity_min.isdigit()) else None,
            feature_ids_all=parse_csv_ints(features),
            building_id=int(building_id) if (building_id and building_id.isdigit()) else None,
            room_types=parse_csv(types),
            exclude_room_ids=None,
            limit=limit,
        )
        data = RoomReadSerializer(rooms, many=True, context={"request": request}).data
        return Response(data)

    # --- Calendario sala ---
    @action(detail=True, methods=["get"], url_path="calendar")
    def calendar_view(self, request, pk=None):
        """
        GET /rooms/{id}/calendar/?start=...&end=...
        """
        room = self.get_object()
        start = _parse_dt_or_400(request, "start")
        end = _parse_dt_or_400(request, "end")
        validate_time_range(start, end)
        # Usa serializer utilitario para uniformar salida
        s = RoomCalendarSerializer(data={"start": start, "end": end}, context={"request": request})
        s.is_valid(raise_exception=True)
        return Response(s.to_representation(room))

    # --- Ocupación ahora ---
    @action(detail=True, methods=["get"], url_path="occupancy")
    def occupancy(self, request, pk=None):
        """
        GET /rooms/{id}/occupancy/?soon=10
        """
        room = self.get_object()
        soon = int(request.query_params.get("soon") or 10)
        status_code = occupancy_now(room, soon_minutes=soon)
        return Response({"room": room.id, "status": status_code, "label": dict(room.OccupancyStatus.choices).get(status_code, status_code)})

    # --- Export ICS ---
    @action(detail=True, methods=["get"], url_path="export/ics")
    def export_ics(self, request, pk=None):
        """
        GET /rooms/{id}/export/ics?start=...&end=...
        """
        room = self.get_object()
        start = _parse_dt_or_400(request, "start")
        end = _parse_dt_or_400(request, "end")
        validate_time_range(start, end)
        ics_text = export_room_ics(room, start, end)
        response = HttpResponse(ics_text, content_type="text/calendar; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{room.short_label()}_{start:%Y%m%d}-{end:%Y%m%d}.ics"'
        return response

    # --- Gestión de fotos ---
    @action(detail=True, methods=["post"], url_path="photos")
    def upload_photo(self, request, pk=None):
        """
        POST multipart/form-data: image, title (opcional)
        """
        room = self.get_object()
        img = request.FILES.get("image")
        if not img:
            raise ValidationError({"image": _("Archivo requerido")})
        title = request.data.get("title") or ""
        photo = RoomPhoto.objects.create(room=room, image=img, title=title, uploaded_by=request.user)
        return Response(RoomPhotoSerializer(photo, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"photos/(?P<photo_id>[^/.]+)")
    def delete_photo(self, request, pk=None, photo_id: str = ""):
        room = self.get_object()
        try:
            photo = room.photos.get(pk=int(photo_id))
        except Exception:
            raise ValidationError({"photo_id": _("Foto no encontrada")})
        # Permisos: admin/manager de sala
        if not (request.user.is_staff or room.managers.filter(id=request.user.id).exists()):
            raise PermissionDenied("No está autorizado para eliminar fotos de esta sala.")
        photo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# =========================
# RoomEquipment (CRUD simple)
# =========================
class RoomEquipmentViewSet(viewsets.ModelViewSet):
    queryset = RoomEquipment.objects.select_related("room").all()
    serializer_class = RoomEquipmentSerializer
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]


# =========================
# Cierres / indisponibilidad
# =========================
class RoomClosureViewSet(viewsets.ModelViewSet):
    queryset = RoomClosure.objects.select_related("room", "room__building").all()
    serializer_class = RoomClosureSerializer
    filterset_class = ClosureFilter
    search_fields = ("title", "description", "room__code", "room__name")
    ordering_fields = ("start", "end", "reason")
    permission_classes = [IsAuthenticatedAndActive]

    def get_permissions(self):
        if self.request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]


# =========================
# Reservas
# =========================
class RoomReservationViewSet(viewsets.ModelViewSet):
    queryset = RoomReservation.objects.select_related(
        "room", "room__building", "course", "teacher", "requested_by", "approved_by"
    ).prefetch_related("requested_features")
    filterset_class = ReservationFilter
    search_fields = ("title", "description", "room__code", "room__name", "room__building__code", "room__building__name")
    ordering_fields = ("start", "end", "status", "purpose")
    permission_classes = [IsAuthenticatedAndActive]

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ReservationWriteSerializer
        return ReservationReadSerializer

    def get_permissions(self):
        # Crear reserva: quien puede reservar
        if self.action in {"create"}:
            return [IsAuthenticatedAndActive(), CanReserveRooms()]
        # Modificar/eliminar: admin/manager; lectura: autenticados
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticatedAndActive(), CanManageRooms()]
        return [IsAuthenticatedAndActive()]

    # --- Export CSV del listado filtrado ---
    @action(detail=False, methods=["get"], url_path="export/csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        csv_text = export_reservations_csv(qs)
        resp = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="reservas.csv"'
        return resp

    # --- Acciones de flujo ---
    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        res = self.get_object()
        res = approve_reservation(approver=request.user, reservation=res)
        return Response(ReservationReadSerializer(res, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        res = self.get_object()
        reason = (request.data.get("reason") or "").strip()
        res = reject_reservation(approver=request.user, reservation=res, reason=reason)
        return Response(ReservationReadSerializer(res, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        res = self.get_object()
        reason = (request.data.get("reason") or "").strip()
        res = cancel_reservation(actor=request.user, reservation=res, reason=reason)
        return Response(ReservationReadSerializer(res, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="check-in")
    def checkin(self, request, pk=None):
        res = self.get_object()
        res = check_in(actor=request.user, reservation=res)
        return Response(ReservationReadSerializer(res, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="check-out")
    def checkout(self, request, pk=None):
        res = self.get_object()
        res = check_out(actor=request.user, reservation=res)
        return Response(ReservationReadSerializer(res, context={"request": request}).data)

    # --- Estudiantes de la reserva (curso o snapshot) ---
    @action(detail=True, methods=["get"], url_path="students")
    def students(self, request, pk=None):
        """
        Devuelve alumnos del curso (si hay .students/.enrollments) o del snapshot.
        Salida simplificada para UI.
        """
        res = self.get_object()
        items: list[dict[str, Any]] = []
        try:
            current = res.course_students()
            for s in current:
                # soporta objetos Student o dicts del snapshot
                if hasattr(s, "id"):
                    full_name = getattr(s, "get_full_name", lambda: "")() or f"{getattr(s, 'first_name', '')} {getattr(s, 'last_name', '')}".strip()
                    items.append({"id": s.id, "name": (full_name or getattr(s, "username", "") or "-")})
                elif isinstance(s, dict):
                    items.append({"id": s.get("id"), "name": s.get("name") or s.get("full_name")})
                else:
                    items.append({"id": None, "name": str(s)})
        except Exception:
            # Fallback: snapshot crudo
            for s in (res.students_snapshot or []):
                items.append(s if isinstance(s, dict) else {"id": None, "name": str(s)})
        return Response(items)
