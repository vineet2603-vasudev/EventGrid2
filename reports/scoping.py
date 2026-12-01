"""
Scoping and permission helpers for the Reports & Analytics Module in EventGrid.
Enforces role-based data isolation:
- Superusers: Full system-wide visibility across all events.
- Managers: Visibility for events they created.
- Ordinary Volunteers: Restricted from management dashboards.
"""
from events.models import Event
from accounts.permissions import is_manager_user


def is_manager_or_admin(user):
    """
    Check if a user has managerial or administrative privileges anywhere in the platform.
    Used to gate access to executive management reports.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or is_manager_user(user):
        return True
    return False


def get_scoped_events(user):
    """
    Returns an Event QuerySet containing only the events that the given user
    is authorized to view reports for.
    """
    if not user or not user.is_authenticated:
        return Event.objects.none()

    # 1. Superuser has platform-wide visibility
    if user.is_superuser:
        return Event.objects.all()

    if is_manager_user(user):
        return Event.objects.filter(created_by=user)

    return Event.objects.none()


def can_view_event_report(user, event):
    """
    Check if a user is authorized to view report metrics for a specific event.
    """
    if not user or not user.is_authenticated or not event:
        return False
    if user.is_superuser:
        return True
    return get_scoped_events(user).filter(pk=event.pk).exists()
