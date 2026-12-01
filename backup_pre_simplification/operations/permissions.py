"""
Permission check utilities for the Operations (Teams & Tasks) module in EventGrid.
"""
from events.permissions import can_manage_event
from .models import Team, TeamMembership, Task


def can_manage_team_structure(user, team_or_event):
    """
    Check if a user can create, edit, deactivate teams, or add/remove team members.
    Restricted to Organization Admins and authorized Event Managers.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    event = team_or_event if hasattr(team_or_event, 'organization') else team_or_event.event
    return can_manage_event(user, event)


def can_manage_team_tasks(user, team):
    """
    Check if a user can create, assign, or edit tasks for a specific team.
    Allowed for Event Managers and the designated Team Lead.
    """
    if not user or not user.is_authenticated:
        return False
    if can_manage_team_structure(user, team):
        return True

    # Check if user is the Team Lead
    if team.team_lead_id == user.pk:
        return True

    return TeamMembership.objects.filter(
        team=team,
        volunteer=user,
        role='TEAM_LEAD',
        is_active=True
    ).exists()


def is_team_member(user, team):
    """
    Check if user is an active member of the team or an event manager.
    """
    if not user or not user.is_authenticated:
        return False
    if can_manage_team_structure(user, team):
        return True

    return TeamMembership.objects.filter(
        team=team,
        volunteer=user,
        is_active=True
    ).exists()


def can_update_task_status(user, task):
    """
    Check if a user can change the progress status of a task.
    Allowed for the assigned volunteer, the Team Lead, or Event Managers.
    """
    if not user or not user.is_authenticated:
        return False
    if task.assigned_to_id == user.pk:
        return True
    return can_manage_team_tasks(user, task.team)


def can_view_event_attendance(user, event):
    """
    Check if user can view attendance dashboard for an event.
    Allowed for Event Managers and active Team Leads in the event.
    """
    if not user or not user.is_authenticated:
        return False
    if can_manage_event(user, event):
        return True
    return TeamMembership.objects.filter(
        team__event=event,
        volunteer=user,
        role='TEAM_LEAD',
        is_active=True
    ).exists()


def can_manage_event_attendance(user, event):
    """
    Check if user can manually correct attendance or generate absent records.
    Restricted to Organization Admins and Event Managers.
    """
    if not user or not user.is_authenticated:
        return False
    return can_manage_event(user, event)

