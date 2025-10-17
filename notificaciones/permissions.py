from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsRecipientOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return getattr(obj, "recipient_id", None) == request.user.id

class IsOwnerSubscription(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return obj.user_id == request.user.id or request.user.is_staff
        return obj.user_id == request.user.id

class IsStaffOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return True if request.method in SAFE_METHODS else bool(request.user and request.user.is_staff)
