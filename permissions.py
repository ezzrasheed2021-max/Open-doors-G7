
from rest_framework.permissions import BasePermission


# =====================================
# صلاحيات المدير
# =====================================

class IsAdmin(BasePermission):

    message = 'هذه الخدمة مخصصة لمدير المنصة فقط.'

    def has_permission(self, request, view):

        user = request.user

        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_superuser
        )


# =====================================
# صلاحيات الخريج
# =====================================

class IsGraduate(BasePermission):

    message = 'هذه الخدمة مخصصة للخريجين فقط.'

    def has_permission(self, request, view):

        user = request.user

        if not user or not user.is_authenticated:
            return False

        profile = getattr(user, 'profile', None)

        return bool(
            profile
            and profile.user_type == 'graduate'
        )


# =====================================
# صلاحيات الشركة
# =====================================

class IsCompany(BasePermission):

    message = 'هذه الخدمة مخصصة للشركات فقط.'

    def has_permission(self, request, view):

        user = request.user

        if not user or not user.is_authenticated:
            return False

        profile = getattr(user, 'profile', None)

        return bool(
            profile
            and profile.user_type == 'company'
        )
