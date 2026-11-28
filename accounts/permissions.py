from rest_framework.permissions import BasePermission

from .models import User


class _RolePermission(BasePermission):
    """Allow only active authenticated users whose role is in allowed_roles."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in self.allowed_roles
        )


class IsTechnicianOrAdmin(_RolePermission):
    allowed_roles = (User.Role.TECHNICIAN, User.Role.ADMIN)


class IsAuditorOrAdmin(_RolePermission):
    allowed_roles = (User.Role.AUDITOR, User.Role.ADMIN)


class IsAdminRole(_RolePermission):
    allowed_roles = (User.Role.ADMIN,)
