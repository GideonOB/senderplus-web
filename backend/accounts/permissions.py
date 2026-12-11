from rest_framework.permissions import BasePermission

from .models import UserRole


def can_manage_deliveries(user):
    return bool(user and user.is_authenticated and user.is_active and (
        user.has_perm("packages.advance_package_status") or user.senderplus_roles.filter(role__in=[
            UserRole.Role.DISPATCHER, UserRole.Role.MANAGER, UserRole.Role.ADMIN,
        ]).exists()
    ))


class CanManageDeliveries(BasePermission):
    """Operations-wide permission. Drivers need assignment-scoped endpoints later."""

    def has_permission(self, request, view):
        return can_manage_deliveries(request.user)
