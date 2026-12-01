"""
Role-based access control and permission helpers for EventGrid.
Enforces the 4-role model: ADMIN, MANAGER, VOLUNTEER, STUDENT.
"""
from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def get_user_role(user):
    """
    Returns the authoritative role string ('ADMIN', 'MANAGER', 'VOLUNTEER', 'STUDENT')
    for an authenticated user. Defaults to 'STUDENT'.
    """
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'ADMIN'
    if hasattr(user, 'profile'):
        return user.profile.role
    return 'STUDENT'


def is_admin_user(user):
    return user.is_authenticated and (user.is_superuser or get_user_role(user) == 'ADMIN')


def is_manager_user(user):
    return user.is_authenticated and (is_admin_user(user) or get_user_role(user) == 'MANAGER')


def is_volunteer_user(user):
    return user.is_authenticated and get_user_role(user) == 'VOLUNTEER'


def is_student_user(user):
    return user.is_authenticated and get_user_role(user) == 'STUDENT'


def admin_required(view_func):
    """Decorator ensuring only users with the ADMIN role can access the view."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not is_admin_user(request.user):
            raise PermissionDenied("Administrative privileges are required to access this resource.")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def manager_required(view_func):
    """Decorator ensuring only Managers or Admins can access the view."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not is_manager_user(request.user):
            raise PermissionDenied("Manager privileges are required to access this resource.")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def volunteer_required(view_func):
    """Decorator ensuring only Volunteers can access the view."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not (is_volunteer_user(request.user) or is_admin_user(request.user)):
            raise PermissionDenied("Volunteer access is required to view this page.")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def can_manage_event(user, event):
    """
    Check if a user is permitted to edit, update, publish, cancel, or delete a specific event:
    - Admins can manage any event.
    - Managers can manage events they created or where no creator is set.
    - Others are not permitted.
    """
    if not user or not user.is_authenticated:
        return False
    if is_admin_user(user):
        return True
    if is_manager_user(user):
        return event.created_by_id == user.pk or event.created_by_id is None
    return False
