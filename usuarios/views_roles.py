from __future__ import annotations

from django.contrib.auth.models import Group
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from .serializers_roles import GroupSerializer
from .services.roles_service import (
    assign_permissions,
    create_group,
    list_groups,
    search_permissions,
)


class RoleViewSet(viewsets.ViewSet):
    """
    Gestión de roles (grupos) y sus permisos.
    /api/usuarios/roles/
    """

    permission_classes = [IsAdminUser]

    # Listado de roles
    def list(self, request):
        groups = list_groups()
        data = GroupSerializer(groups, many=True).data
        return Response(data)

    # Crear nuevo rol
    def create(self, request):
        name = (request.data.get("name") or "").strip()
        perms = request.data.get("permissions") or []
        if not name:
            return Response({"detail": "Nombre de grupo requerido."}, status=400)
        grp = create_group(name, perms)
        return Response(GroupSerializer(grp).data, status=201)

    # Obtener un rol
    def retrieve(self, request, pk=None):
        try:
            grp = Group.objects.get(pk=pk)
        except Group.DoesNotExist:
            return Response({"detail": "Grupo no encontrado."}, status=404)
        return Response(GroupSerializer(grp).data)

    # Actualizar permisos de un grupo
    def partial_update(self, request, pk=None):
        try:
            grp = Group.objects.get(pk=pk)
        except Group.DoesNotExist:
            return Response({"detail": "Grupo no encontrado."}, status=404)

        perms = request.data.get("permissions") or []
        assign_permissions(grp, perms)
        return Response(GroupSerializer(grp).data)

    # Eliminar grupo
    def destroy(self, request, pk=None):
        try:
            grp = Group.objects.get(pk=pk)
        except Group.DoesNotExist:
            return Response({"detail": "Grupo no encontrado."}, status=404)
        grp.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # Buscar permisos
    @action(detail=False, methods=["get"], url_path="search-perms", permission_classes=[IsAuthenticated])
    def search_perms(self, request):
        term = (request.query_params.get("q") or "").strip()
        if not term:
            return Response([], status=200)
        results = search_permissions(term)
        return Response(results, status=200)
