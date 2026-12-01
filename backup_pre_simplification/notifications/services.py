"""
Notification dispatch and targeting services for EventGrid.
Generates focused, in-app notifications to authorized managers, team leads, and eligible responders.
"""
import datetime
from django.contrib.auth.models import User
from organizations.models import Membership
from operations.models import VolunteerApplication, VolunteerAssignment, Team, TeamMembership
from .models import Notification


def create_notification(recipient, title, message, notification_type='GENERAL',
                        related_event=None, related_incident=None, related_manpower=None):
    """
    Creates and saves a database-backed notification for a specific recipient.
    """
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        notification_type=notification_type,
        related_event=related_event,
        related_incident=related_incident,
        related_manpower=related_manpower
    )


def get_event_managers(event):
    """
    Identifies authorized managers for an event (creator, organization admins/managers).
    """
    managers = set()
    if event.created_by:
        managers.add(event.created_by)

    org_admin_users = User.objects.filter(
        memberships__organization=event.organization,
        memberships__role__in=['ADMIN', 'MANAGER'],
        memberships__is_active=True
    )
    for u in org_admin_users:
        managers.add(u)

    return list(managers)


def notify_incident_reported(incident):
    """
    Delivers targeted notifications upon incident creation to:
    1. Authorized Event Managers
    2. Relevant Team Lead (if assigned or matching category)
    3. Eligible technical/specialized responders
    """
    event = incident.event
    recipients = set(get_event_managers(event))

    # Relevant team lead and members if assigned_team is set
    if incident.assigned_team:
        if incident.assigned_team.team_lead:
            recipients.add(incident.assigned_team.team_lead)
        members = incident.assigned_team.memberships.filter(is_active=True).values_list('volunteer', flat=True)
        recipients.update(User.objects.filter(id__in=members))
    else:
        # Match category to relevant team (e.g. TECHNICAL -> Tech / Technical team)
        cat_lower = incident.category.lower()
        matching_teams = Team.objects.filter(
            event=event,
            is_active=True,
            name__icontains=cat_lower[:4]  # Matches Tech, Secu, Logi, etc.
        )
        for t in matching_teams:
            if t.team_lead:
                recipients.add(t.team_lead)

    # Exclude reporter from alert if they are already in the recipients list
    recipients.discard(incident.reported_by)

    for r in recipients:
        create_notification(
            recipient=r,
            title=f"Incident Reported: {incident.title}",
            message=f"[{incident.get_priority_display()} - {incident.get_category_display()}] "
                    f"Reported at {incident.location_zone} by {incident.reported_by.username}. "
                    f"{incident.description[:120]}...",
            notification_type='INCIDENT',
            related_event=event,
            related_incident=incident
        )


def notify_incident_assigned(incident_assignment):
    """
    Notifies a volunteer when they are assigned to respond to an incident.
    """
    incident = incident_assignment.incident
    create_notification(
        recipient=incident_assignment.volunteer,
        title=f"Incident Assignment: {incident.title}",
        message=f"You have been assigned to resolve incident '{incident.title}' at {incident.location_zone} "
                f"by {incident_assignment.assigned_by.username}. Please respond to accept or decline.",
        notification_type='ASSIGNMENT',
        related_event=incident.event,
        related_incident=incident
    )


def notify_incident_response(incident_assignment):
    """
    Notifies the delegating manager when an assigned volunteer accepts or declines.
    """
    incident = incident_assignment.incident
    status_str = incident_assignment.get_status_display()
    create_notification(
        recipient=incident_assignment.assigned_by,
        title=f"Assignment {status_str}: {incident.title}",
        message=f"{incident_assignment.volunteer.username} has {status_str.lower()} the assignment "
                f"for incident '{incident.title}' at {incident.location_zone}.",
        notification_type='ASSIGNMENT',
        related_event=incident.event,
        related_incident=incident
    )


def notify_incident_status_changed(incident, old_status, new_status, updated_by):
    """
    Notifies the reporter and assigned responder when status progresses.
    """
    recipients = set()
    if incident.reported_by and incident.reported_by != updated_by:
        recipients.add(incident.reported_by)
    if incident.assigned_to and incident.assigned_to != updated_by:
        recipients.add(incident.assigned_to)

    for r in recipients:
        create_notification(
            recipient=r,
            title=f"Incident Status Update: {incident.title}",
            message=f"Status changed from {old_status} to {new_status} by {updated_by.username}.",
            notification_type='INCIDENT',
            related_event=incident.event,
            related_incident=incident
        )


def notify_manpower_request_broadcast(manpower_request):
    """
    Broadcasts manpower alert to eligible backup volunteers for this event
    who do NOT have conflicting assignments during the requested time window.
    """
    event = manpower_request.event
    req_date = manpower_request.reporting_date
    req_time = manpower_request.reporting_time
    if isinstance(req_time, str):
        req_time = datetime.time.fromisoformat(req_time)

    end_t = manpower_request.end_time or (
        datetime.datetime.combine(req_date, req_time) + datetime.timedelta(hours=4)
    ).time()
    if isinstance(end_t, str):
        end_t = datetime.time.fromisoformat(end_t)

    req_start_dt = datetime.datetime.combine(req_date, req_time)
    req_end_dt = datetime.datetime.combine(req_date, end_t)

    # Approved applicants for this event
    approved_volunteers = User.objects.filter(
        volunteer_applications__event=event,
        volunteer_applications__status='APPROVED'
    ).distinct()

    for v in approved_volunteers:
        # Check conflicting assignments
        active_assignments = VolunteerAssignment.objects.filter(
            volunteer=v,
            status__in=['ASSIGNED', 'CONFIRMED']
        )
        has_conflict = False
        for a in active_assignments:
            a_start = datetime.datetime.combine(a.start_date, a.start_time)
            a_end = datetime.datetime.combine(a.end_date, a.end_time)
            if req_start_dt < a_end and a_start < req_end_dt:
                has_conflict = True
                break

        if not has_conflict:
            create_notification(
                recipient=v,
                title=f"Manpower Needed: {manpower_request.required_role}",
                message=f"Urgent manpower requested for {event.title} at {manpower_request.location_zone} "
                        f"on {req_date.strftime('%b %d')} at {req_time.strftime('%H:%M')}. "
                        f"Role: {manpower_request.required_role}.",
                notification_type='MANPOWER',
                related_event=event,
                related_manpower=manpower_request
            )
