"""
Scoping and permission helpers for the Reports & Analytics Module in EventGrid.
Enforces strict multi-tenant and role-based data isolation:
- Superusers: Full system-wide visibility across all organizations and events.
- Organization Admins: Scoped strictly to events within their organization.
- Department/Club Managers: Scoped strictly to events organized by their department or club.
- Ordinary Volunteers: Restricted from management dashboards; allowed only their personal summary.
"""
from django.db.models import Q
from events.models import Event
from organizations.models import Membership


def is_manager_or_admin(user):
    """
    Check if a user has managerial or administrative privileges anywhere in the platform.
    Used to gate access to executive management reports.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return Membership.objects.filter(
        user=user,
        role__in=['ADMIN', 'MANAGER'],
        is_active=True
    ).exists()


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

    # 2. Collect active memberships
    active_memberships = Membership.objects.filter(user=user, is_active=True)
    if not active_memberships.exists():
        return Event.objects.none()

    q_filter = Q()

    # A. Organization Admin role (full access to all events in the organization)
    admin_org_ids = active_memberships.filter(role='ADMIN').values_list('organization_id', flat=True)
    if admin_org_ids:
        q_filter |= Q(organization_id__in=admin_org_ids)

    # B. Manager roles (org-wide, department-specific, or club-specific)
    manager_memberships = active_memberships.filter(role='MANAGER')
    for m in manager_memberships:
        if m.club_id is None and m.department_id is None:
            # Org-wide manager
            q_filter |= Q(organization_id=m.organization_id)
        elif m.club_id is not None:
            # Club-level manager
            q_filter |= Q(organizer_club_id=m.club_id)
        elif m.department_id is not None:
            # Department-level manager
            q_filter |= Q(department_id=m.department_id)

    # C. Events created by this user in organizations where they have active membership
    user_org_ids = active_memberships.values_list('organization_id', flat=True)
    q_filter |= Q(created_by=user, organization_id__in=user_org_ids)

    if not q_filter:
        return Event.objects.none()

    return Event.objects.filter(q_filter).distinct()


def can_view_event_report(user, event):
    """
    Check if a user is authorized to view report metrics for a specific event.
    """
    if not user or not user.is_authenticated or not event:
        return False
    if user.is_superuser:
        return True
    return get_scoped_events(user).filter(pk=event.pk).exists()
