"""
Permission check helpers for the Event Management Module in EventGrid.
Reuses the existing Membership model to cleanly enforce role-based access.
"""
from organizations.models import Membership


def can_manage_event(user, event):
    """
    Check if a user is authorized to edit, publish, cancel, or manage registrations for an event.
    - Superusers: always authorized.
    - Organization Admin: authorized for all events in their organization.
    - Manager: authorized if org-wide manager, or if they manage the organizing club or department.
    - Ordinary volunteers or participants: not authorized.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    # 1. Check if user is Organization Admin
    is_admin = Membership.objects.filter(
        user=user,
        organization=event.organization,
        role='ADMIN',
        is_active=True
    ).exists()
    if is_admin:
        return True

    # 2. Check if user is a Manager in this organization
    manager_memberships = Membership.objects.filter(
        user=user,
        organization=event.organization,
        role='MANAGER',
        is_active=True
    )
    for m in manager_memberships:
        # General organization-level manager
        if m.club is None and m.department is None:
            return True
        # Club manager matching the event's organizing club
        if event.organizer_club and m.club_id == event.organizer_club_id:
            return True
        # Department manager matching the event's department
        if event.department and m.department_id == event.department_id:
            return True

    # 3. Creator check if still a manager/admin in the organization
    if event.created_by_id == user.pk and manager_memberships.exists():
        return True

    return False


def can_create_event_in_org(user, organization, club=None, department=None):
    """
    Check if a user can create an event within the given organization, optionally under a club/dept.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    # Admin check
    if Membership.objects.filter(user=user, organization=organization, role='ADMIN', is_active=True).exists():
        return True

    # Manager check
    manager_qs = Membership.objects.filter(user=user, organization=organization, role='MANAGER', is_active=True)
    if not manager_qs.exists():
        return False

    if club:
        if manager_qs.filter(club=club).exists() or manager_qs.filter(club__isnull=True, department__isnull=True).exists():
            return True
    elif department:
        if manager_qs.filter(department=department).exists() or manager_qs.filter(club__isnull=True, department__isnull=True).exists():
            return True
    else:
        # Any manager in the organization can create an event
        return True

    return False


def can_view_event(user, event):
    """
    Determine if a user has access to view the event based on status and visibility.
    """
    # Organizers / Managers can always view their events
    if can_manage_event(user, event):
        return True

    # Drafts are not visible to ordinary users
    if event.status == 'DRAFT':
        return False

    # Private events only visible to managers
    if event.visibility == 'PRIVATE':
        return False

    # Organization-only visibility requires active membership
    if event.visibility == 'ORGANIZATION_ONLY':
        if not user or not user.is_authenticated:
            return False
        return Membership.objects.filter(user=user, organization=event.organization, is_active=True).exists()

    # Public visibility
    return True
