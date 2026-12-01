"""
Permission helper utilities for the Notification & Incident Management Module in EventGrid.
"""
from events.permissions import can_manage_event
from events.models import EventRegistration
from operations.models import VolunteerAssignment, TeamMembership
from operations.permissions import can_manage_team_tasks


def can_report_incident(user, event):
    """
    Check if a user is eligible to report an operational incident for an event.
    Eligible users include: Event Managers, Org Admins, Assigned Volunteers, Active Team Members, and Confirmed Attendees.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    if can_manage_event(user, event):
        return True

    # Active volunteer assignment
    has_assignment = VolunteerAssignment.objects.filter(
        event=event,
        volunteer=user,
        status__in=['ASSIGNED', 'CONFIRMED']
    ).exists()
    if has_assignment:
        return True

    # Active team member
    is_team_member = TeamMembership.objects.filter(
        team__event=event,
        volunteer=user,
        is_active=True
    ).exists()
    if is_team_member:
        return True

    # Confirmed attendee
    is_registered = EventRegistration.objects.filter(
        event=event,
        participant=user,
        status='CONFIRMED'
    ).exists()
    return is_registered


def can_manage_incident(user, incident):
    """
    Full management permission: can assign, reassign, change status, and close an incident.
    Restricted to Event Managers and Organization Admins.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return can_manage_event(user, incident.event)


def can_acknowledge_incident(user, incident):
    """
    Check if a user can acknowledge an incident.
    Allowed for Event Managers and Team Leads of the assigned team.
    """
    if can_manage_incident(user, incident):
        return True
    if incident.assigned_team:
        return can_manage_team_tasks(user, incident.assigned_team)
    return False


def can_update_incident_status(user, incident):
    """
    Check if a user can update the progress status of an incident.
    Allowed for Event Managers, Team Leads of the assigned team, and the currently assigned responder.
    """
    if can_manage_incident(user, incident):
        return True
    if incident.assigned_to_id == user.pk:
        return True
    if incident.assigned_team and can_manage_team_tasks(user, incident.assigned_team):
        return True
    return False


def can_manage_manpower_requests(user, event):
    """
    Check if user can create or manage manpower requests.
    Allowed for Event Managers and Team Leads within the event.
    """
    if not user or not user.is_authenticated:
        return False
    if can_manage_event(user, event):
        return True
    # Team Leads in this event
    return TeamMembership.objects.filter(
        team__event=event,
        volunteer=user,
        role='TEAM_LEAD',
        is_active=True
    ).exists()
