"""DRF permissions for AI endpoints, based on the app's resolved user role."""
from rest_framework.permissions import BasePermission

from services.core.accounts.decorators import get_user_role


class _RolePermission(BasePermission):
    roles: tuple[str, ...] = ()
    message = "Your role is not allowed to use this AI feature."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if get_user_role(user) not in self.roles:
            return False
        # COPPA: a student under 13 may use the AI only once the school has authorised educational collection.
        from services.core.privacy.us_service import coppa_blocks

        if coppa_blocks(user, getattr(request, 'tenant', None)):
            self.message = "The school has not yet authorised AI use for students under 13."
            return False
        return True


class IsAIAdmin(_RolePermission):
    roles = ("admin",)


class IsAIStaff(_RolePermission):
    """Admins and accountants."""
    roles = ("admin", "accountant")


class IsRiskViewer(_RolePermission):
    """Admins, accountants and teachers. Risk scores are advice for staff and are not shown to families."""
    roles = ("admin", "accountant", "teacher")


class IsAIEducator(_RolePermission):
    """Admins and teachers — content generation (lesson plans, quizzes)."""
    roles = ("admin", "teacher")


class HasAIRole(_RolePermission):
    """Any recognised ERP role (excludes authenticated users with no role)."""
    roles = ("admin", "accountant", "teacher", "student", "parent")
