"""
Views for the Notification & Incident Management Module in EventGrid.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from events.models import Event
from events.permissions import can_manage_event
from .models import Notification, Incident, IncidentAssignment, ManpowerRequest, ManpowerResponse
from .forms import (
    IncidentReportForm,
    IncidentAssignmentForm,
    IncidentStatusUpdateForm,
    ManpowerRequestForm,
)
from .permissions import (
    can_report_incident,
    can_manage_incident,
    can_acknowledge_incident,
    can_update_incident_status,
    can_manage_manpower_requests,
)
from .services import (
    notify_incident_reported,
    notify_incident_assigned,
    notify_incident_response,
    notify_incident_status_changed,
    notify_manpower_request_broadcast,
)


# ==============================================================================
# In-App Notifications Views
# ==============================================================================

@login_required
def notification_list_view(request):
    """
    Personal notification center.
    Lists user's notifications with type filters (All, Unread, Incident, Manpower, Assignment).
    """
    user = request.user
    notifications = Notification.objects.filter(recipient=user).select_related(
        'related_event', 'related_incident', 'related_manpower'
    )

    type_filter = request.GET.get('type')
    unread_only = request.GET.get('unread') == 'true'

    if unread_only:
        notifications = notifications.filter(is_read=False)

    if type_filter in ['INCIDENT', 'MANPOWER', 'ASSIGNMENT', 'GENERAL']:
        notifications = notifications.filter(notification_type=type_filter)

    # Metrics
    unread_count = Notification.objects.filter(recipient=user, is_read=False).count()
    incident_count = Notification.objects.filter(recipient=user, notification_type='INCIDENT').count()
    manpower_count = Notification.objects.filter(recipient=user, notification_type='MANPOWER').count()
    assignment_count = Notification.objects.filter(recipient=user, notification_type='ASSIGNMENT').count()

    return render(request, 'notifications/notification_list.html', {
        'notifications': notifications,
        'type_filter': type_filter,
        'unread_only': unread_only,
        'unread_count': unread_count,
        'incident_count': incident_count,
        'manpower_count': manpower_count,
        'assignment_count': assignment_count,
    })


@login_required
def mark_notification_read_view(request, notification_id):
    """
    Mark an individual notification as read.
    Users cannot modify or access another user's notifications.
    """
    notification = get_object_or_404(Notification, pk=notification_id, recipient=request.user)
    notification.mark_as_read()

    # If clicked "Open Related Item", redirect to incident or manpower request
    next_url = request.GET.get('next')
    if next_url:
        return redirect(next_url)

    if notification.related_incident_id:
        return redirect('notifications:incident_detail', incident_id=notification.related_incident_id)
    if notification.related_manpower_id:
        return redirect('notifications:manpower_detail', request_id=notification.related_manpower_id)

    return redirect('notifications:notification_list')


@login_required
def mark_all_notifications_read_view(request):
    """
    Marks all unread notifications for the authenticated user as read.
    """
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect('notifications:notification_list')


# ==============================================================================
# Incident Management Views
# ==============================================================================

@login_required
def incident_list_view(request):
    """
    Displays operational incidents relevant to the user:
    - Event Managers see all incidents for their events.
    - Volunteers see incidents they reported or are assigned to resolve.
    """
    user = request.user
    status_filter = request.GET.get('status')
    priority_filter = request.GET.get('priority')

    # Query all events user can manage
    all_events = Event.objects.all()
    managed_event_ids = [e.id for e in all_events if can_manage_event(user, e)]

    # Incidents visible: managed by user, reported by user, or assigned to user
    incidents = Incident.objects.filter(
        models_q_filter(user, managed_event_ids)
    ).select_related('event', 'reported_by', 'assigned_team', 'assigned_to').distinct()

    if status_filter in ['REPORTED', 'ACKNOWLEDGED', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED']:
        incidents = incidents.filter(status=status_filter)

    if priority_filter in ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']:
        incidents = incidents.filter(priority=priority_filter)

    return render(request, 'notifications/incident_list.html', {
        'incidents': incidents,
        'status_filter': status_filter,
        'priority_filter': priority_filter,
    })


def models_q_filter(user, managed_event_ids):
    from django.db.models import Q
    if user.is_superuser:
        return Q()
    return Q(event_id__in=managed_event_ids) | Q(reported_by=user) | Q(assigned_to=user) | Q(assigned_team__memberships__volunteer=user)


@login_required
def incident_create_view(request, event_id):
    """
    Report an operational incident during an event.
    Enforces eligible relationship validation.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_report_incident(request.user, event):
        raise PermissionDenied("You must be an authorized staff member, volunteer, or attendee of this event to report an incident.")

    if request.method == 'POST':
        form = IncidentReportForm(request.POST)
        if form.is_valid():
            incident = form.save(commit=False)
            incident.event = event
            incident.reported_by = request.user
            incident.status = 'REPORTED'
            incident.save()

            # Trigger targeted notifications to managers & team leads
            notify_incident_reported(incident)

            messages.success(request, f"Incident '{incident.title}' has been reported. Responders have been alerted.")
            return redirect('notifications:incident_detail', incident_id=incident.id)
    else:
        form = IncidentReportForm()

    return render(request, 'notifications/incident_form.html', {
        'form': form,
        'event': event,
    })


@login_required
def incident_detail_view(request, incident_id):
    """
    Detailed incident triage hub.
    Shows situation description, location zone, assigned team, responder assignments, and audit logs.
    """
    incident = get_object_or_404(
        Incident.objects.select_related('event__organization', 'reported_by', 'assigned_team', 'assigned_to'),
        pk=incident_id
    )

    is_manager = can_manage_incident(request.user, incident)
    can_ack = can_acknowledge_incident(request.user, incident)
    can_update = can_update_incident_status(request.user, incident)

    assignments = incident.assignments.select_related('volunteer', 'assigned_by').all()
    user_pending_assignment = assignments.filter(volunteer=request.user, status='PENDING').first()

    status_form = IncidentStatusUpdateForm(is_manager=is_manager, instance=incident)

    return render(request, 'notifications/incident_detail.html', {
        'incident': incident,
        'event': incident.event,
        'assignments': assignments,
        'is_manager': is_manager,
        'can_ack': can_ack,
        'can_update': can_update,
        'user_pending_assignment': user_pending_assignment,
        'status_form': status_form,
    })


@login_required
def incident_assign_view(request, incident_id):
    """
    Assign an incident to a specialized operational team and/or volunteer responder.
    Restricted to Event Managers.
    """
    incident = get_object_or_404(Incident.objects.select_related('event'), pk=incident_id)
    if not can_manage_incident(request.user, incident):
        raise PermissionDenied("You do not have permission to assign responders to this incident.")

    if request.method == 'POST':
        form = IncidentAssignmentForm(incident=incident, data=request.POST, instance=incident)
        if form.is_valid():
            incident = form.save(commit=False)
            if incident.assigned_to:
                # Update status to ASSIGNED if still REPORTED or ACKNOWLEDGED
                if incident.status in ['REPORTED', 'ACKNOWLEDGED']:
                    incident.status = 'ASSIGNED'
                incident.save()

                # Record IncidentAssignment record
                assignment, _ = IncidentAssignment.objects.get_or_create(
                    incident=incident,
                    volunteer=incident.assigned_to,
                    defaults={'assigned_by': request.user, 'status': 'PENDING'}
                )
                notify_incident_assigned(assignment)
                messages.success(request, f"Incident assigned to {incident.assigned_to.username}. Alert notification sent.")
            else:
                if incident.assigned_team and incident.status == 'REPORTED':
                    incident.status = 'ASSIGNED'
                incident.save()
                messages.success(request, f"Incident assigned to squad {incident.assigned_team.name}.")

            return redirect('notifications:incident_detail', incident_id=incident.id)
    else:
        form = IncidentAssignmentForm(incident=incident, instance=incident)

    return render(request, 'notifications/incident_assignment.html', {
        'form': form,
        'incident': incident,
        'event': incident.event,
    })


@login_required
def incident_acknowledge_view(request, incident_id):
    """
    Team Leads or Managers acknowledge receipt of an incident.
    """
    incident = get_object_or_404(Incident, pk=incident_id)
    if not can_acknowledge_incident(request.user, incident):
        raise PermissionDenied("You do not have permission to acknowledge this incident.")

    if request.method == 'POST':
        old_status = incident.get_status_display()
        incident.status = 'ACKNOWLEDGED'
        incident.save()
        notify_incident_status_changed(incident, old_status, 'Acknowledged', request.user)
        messages.success(request, f"Incident '{incident.title}' acknowledged.")

    return redirect('notifications:incident_detail', incident_id=incident.id)


@login_required
def incident_respond_assignment_view(request, assignment_id):
    """
    Assigned volunteer accepts or declines their incident dispatch assignment.
    """
    assignment = get_object_or_404(
        IncidentAssignment.objects.select_related('incident__event'),
        pk=assignment_id,
        volunteer=request.user
    )

    action = request.POST.get('action')
    if action == 'accept':
        # Ensure no concurrent active responder
        other_active = IncidentAssignment.objects.filter(
            incident=assignment.incident,
            status='ACCEPTED'
        ).exclude(pk=assignment.pk)
        if other_active.exists():
            messages.error(request, "Another responder has already accepted and is actively resolving this incident.")
            return redirect('notifications:incident_detail', incident_id=assignment.incident.id)

        assignment.status = 'ACCEPTED'
        assignment.responded_at = timezone.now()
        assignment.save()

        # Update incident status to IN_PROGRESS and confirm assigned_to
        incident = assignment.incident
        incident.assigned_to = request.user
        incident.status = 'IN_PROGRESS'
        incident.save()

        notify_incident_response(assignment)
        messages.success(request, f"You accepted the assignment for incident '{incident.title}'.")

    elif action == 'decline':
        assignment.status = 'DECLINED'
        assignment.responded_at = timezone.now()
        assignment.save()

        # If incident had this user as assigned_to, clear it so managers can reassign
        incident = assignment.incident
        if incident.assigned_to == request.user:
            incident.assigned_to = None
            incident.status = 'ACKNOWLEDGED'
            incident.save()

        notify_incident_response(assignment)
        messages.info(request, f"You declined the assignment for incident '{incident.title}'.")

    return redirect('notifications:incident_detail', incident_id=assignment.incident.id)


@login_required
def incident_update_status_view(request, incident_id):
    """
    Update progress status (e.g. In Progress -> Resolved -> Closed).
    Enforces that only authorized managers can close an incident.
    """
    incident = get_object_or_404(Incident.objects.select_related('event'), pk=incident_id)
    if not can_update_incident_status(request.user, incident):
        raise PermissionDenied("You do not have permission to update the status of this incident.")

    is_manager = can_manage_incident(request.user, incident)

    if request.method == 'POST':
        form = IncidentStatusUpdateForm(is_manager=is_manager, data=request.POST, instance=incident)
        if form.is_valid():
            new_status = form.cleaned_data['status']
            if new_status == 'CLOSED' and not is_manager:
                raise PermissionDenied("Only authorized event managers can close an incident.")

            old_status = incident.get_status_display()
            incident = form.save()

            # Complete active assignment if resolved
            if incident.status in ['RESOLVED', 'CLOSED']:
                incident.assignments.filter(status='ACCEPTED').update(status='COMPLETED')

            notify_incident_status_changed(incident, old_status, incident.get_status_display(), request.user)
            messages.success(request, f"Incident status updated to {incident.get_status_display()}.")

    return redirect('notifications:incident_detail', incident_id=incident.id)


# ==============================================================================
# Manpower Requests Views
# ==============================================================================

@login_required
def manpower_request_list_view(request):
    """
    List active manpower requests.
    Event Managers view all requests. Volunteers view open opportunities.
    """
    user = request.user
    requests = ManpowerRequest.objects.select_related('event__organization', 'team', 'requested_by').all()

    status_filter = request.GET.get('status')
    if status_filter in ['OPEN', 'PARTIALLY_FILLED', 'FILLED', 'CANCELLED', 'CLOSED']:
        requests = requests.filter(status=status_filter)

    return render(request, 'notifications/manpower_request_list.html', {
        'requests': requests,
        'status_filter': status_filter,
    })


@login_required
def manpower_request_create_view(request, event_id):
    """
    Create an on-demand manpower request for backup volunteers.
    Allowed for Event Managers and Team Leads.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_manage_manpower_requests(request.user, event):
        raise PermissionDenied("You do not have permission to request manpower for this event.")

    if request.method == 'POST':
        form = ManpowerRequestForm(event=event, data=request.POST)
        if form.is_valid():
            req = form.save(commit=False)
            req.event = event
            req.requested_by = request.user
            req.status = 'OPEN'
            req.save()

            # Broadcast targeted alerts to eligible backup volunteers
            notify_manpower_request_broadcast(req)

            messages.success(request, f"Manpower request for {req.quantity} '{req.required_role}' created. Eligible backup volunteers alerted.")
            return redirect('notifications:manpower_detail', request_id=req.id)
    else:
        form = ManpowerRequestForm(event=event)

    return render(request, 'notifications/manpower_request_form.html', {
        'form': form,
        'event': event,
    })


@login_required
def manpower_request_detail_view(request, request_id):
    """
    Detail view of a manpower request showing remaining slots, response status, and applicant list.
    """
    req = get_object_or_404(
        ManpowerRequest.objects.select_related('event__organization', 'team', 'requested_by'),
        pk=request_id
    )
    can_manage = can_manage_manpower_requests(request.user, req.event)

    # Volunteer's own response
    my_response = req.responses.filter(volunteer=request.user).first()

    # All responses for manager review
    responses = req.responses.select_related('volunteer__profile', 'confirmed_by').all()

    return render(request, 'notifications/manpower_request_detail.html', {
        'request_obj': req,
        'event': req.event,
        'can_manage': can_manage,
        'my_response': my_response,
        'responses': responses,
    })


@login_required
def manpower_respond_view(request, request_id):
    """
    Volunteer accepts or declines an on-demand manpower request.
    Prevents duplicate responses.
    """
    req = get_object_or_404(ManpowerRequest, pk=request_id)
    if req.status in ['CANCELLED', 'CLOSED']:
        messages.error(request, "This manpower request is no longer active.")
        return redirect('notifications:manpower_detail', request_id=req.id)

    action = request.POST.get('action')
    new_status = 'ACCEPTED' if action == 'accept' else 'DECLINED'

    response_obj, created = ManpowerResponse.objects.get_or_create(
        request=req,
        volunteer=request.user,
        defaults={'response_status': new_status, 'responded_at': timezone.now()}
    )
    if not created:
        if response_obj.response_status == 'CONFIRMED':
            messages.warning(request, "You have already been confirmed for this position.")
            return redirect('notifications:manpower_detail', request_id=req.id)
        response_obj.response_status = new_status
        response_obj.responded_at = timezone.now()
        response_obj.save()

    status_text = "accepted" if new_status == 'ACCEPTED' else "declined"
    messages.success(request, f"You {status_text} the manpower request for '{req.required_role}'.")
    return redirect('notifications:manpower_detail', request_id=req.id)


@login_required
def manpower_confirm_response_view(request, response_id):
    """
    Event Manager confirms a volunteer who accepted the manpower request.
    Validates capacity limit and schedule conflicts.
    """
    resp = get_object_or_404(
        ManpowerResponse.objects.select_related('request__event', 'volunteer'),
        pk=response_id
    )
    if not can_manage_manpower_requests(request.user, resp.request.event):
        raise PermissionDenied("You do not have permission to confirm volunteers for this request.")

    if request.method == 'POST':
        resp.response_status = 'CONFIRMED'
        resp.confirmed_by = request.user
        try:
            resp.full_clean()
            resp.save()
            messages.success(request, f"{resp.volunteer.username} confirmed for '{resp.request.required_role}'. Position filled.")
        except ValidationError as e:
            messages.error(request, f"Cannot confirm volunteer: {', '.join(e.messages)}")

    return redirect('notifications:manpower_detail', request_id=resp.request.id)


@login_required
def manpower_cancel_view(request, request_id):
    """
    Manager cancels an open manpower request.
    """
    req = get_object_or_404(ManpowerRequest, pk=request_id)
    if not can_manage_manpower_requests(request.user, req.event):
        raise PermissionDenied("You do not have permission to cancel this manpower request.")

    if request.method == 'POST':
        req.status = 'CANCELLED'
        req.save()
        messages.success(request, f"Manpower request for '{req.required_role}' has been cancelled.")

    return redirect('notifications:manpower_detail', request_id=req.id)
