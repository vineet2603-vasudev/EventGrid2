"""
Views for the Volunteer Management Module in EventGrid.
Handles volunteer applications, personal availability schedules, manager assignments, and backup volunteer pool.
"""
import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from events.models import Event
from events.permissions import can_manage_event
from organizations.models import Membership
from .models import (
    VolunteerApplication,
    VolunteerAvailability,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from .forms import (
    VolunteerApplicationForm,
    VolunteerAvailabilityForm,
    VolunteerAssignmentForm,
    TeamForm,
    TeamMembershipForm,
    TaskForm,
    TaskStatusUpdateForm,
    AttendanceCorrectionForm,
)
from .permissions import (
    can_manage_team_structure,
    can_manage_team_tasks,
    is_team_member,
    can_update_task_status,
    can_view_event_attendance,
    can_manage_event_attendance,
)
from .attendance_services import (
    check_in_volunteer,
    check_out_volunteer,
    generate_absent_records,
    get_assignment_window,
)


# ==============================================================================
# Volunteer Dashboards & History
# ==============================================================================

@login_required
def volunteer_dashboard_view(request):
    """
    Primary dashboard for volunteers and operational managers.
    Displays pending/approved applications, upcoming assignments, and manager operational summaries.
    """
    user = request.user

    # Volunteer view metrics
    my_applications = VolunteerApplication.objects.filter(volunteer=user).select_related('event')
    pending_apps = my_applications.filter(status='PENDING')
    approved_apps = my_applications.filter(status='APPROVED')
    rejected_apps = my_applications.filter(status='REJECTED')

    my_assignments = VolunteerAssignment.objects.filter(volunteer=user).select_related('event__organization')
    upcoming_assignments = my_assignments.filter(status__in=['ASSIGNED', 'CONFIRMED'])
    completed_assignments = my_assignments.filter(status='COMPLETED')

    recent_availability = VolunteerAvailability.objects.filter(volunteer=user).order_by('date')[:5]

    # Manager view metrics (events the user is authorized to manage)
    all_events = Event.objects.select_related('organization', 'organizer_club').all()
    managed_events = [e for e in all_events if can_manage_event(user, e)]
    managed_event_ids = [e.id for e in managed_events]

    received_applications = []
    if managed_event_ids:
        received_applications = VolunteerApplication.objects.filter(
            event_id__in=managed_event_ids,
            status='PENDING'
        ).select_related('event', 'volunteer__profile')

    return render(request, 'operations/volunteer_dashboard.html', {
        'pending_apps_count': pending_apps.count(),
        'approved_apps_count': approved_apps.count(),
        'rejected_apps_count': rejected_apps.count(),
        'upcoming_assignments': upcoming_assignments,
        'completed_assignments': completed_assignments,
        'recent_availability': recent_availability,
        'managed_events': managed_events,
        'received_applications': received_applications,
        'is_manager': len(managed_events) > 0,
    })


@login_required
def volunteer_history_view(request):
    """
    Displays the user's historical operational assignments across organizations and clubs.
    """
    assignments = VolunteerAssignment.objects.filter(
        volunteer=request.user
    ).select_related('event__organization', 'event__organizer_club').order_by('-start_date')

    return render(request, 'operations/volunteer_history.html', {
        'assignments': assignments,
    })


# ==============================================================================
# Volunteer Applications Workflow
# ==============================================================================

@login_required
def apply_volunteer_view(request, event_id):
    """
    Submit an application to volunteer for an active published event.
    """
    event = get_object_or_404(Event, pk=event_id)

    if event.status != 'PUBLISHED':
        messages.error(request, 'Volunteer applications are only open for published events.')
        return redirect('events:event_detail', pk=event.pk)

    # Prevent duplicate active application
    existing = VolunteerApplication.objects.filter(
        event=event,
        volunteer=request.user,
        status__in=['PENDING', 'APPROVED']
    ).first()
    if existing:
        messages.info(request, f'You already have an active application ({existing.get_status_display()}) for this event.')
        return redirect('operations:my_applications')

    if request.method == 'POST':
        form = VolunteerApplicationForm(request.POST)
        if form.is_valid():
            app = form.save(commit=False)
            app.event = event
            app.volunteer = request.user
            app.status = 'PENDING'
            try:
                app.save()
                messages.success(request, f'Your volunteer application for "{event.title}" has been submitted for review!')
                return redirect('operations:my_applications')
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = VolunteerApplicationForm()

    return render(request, 'operations/application_form.html', {
        'form': form,
        'event': event,
    })


@login_required
def my_applications_view(request):
    """
    Lists all volunteer applications submitted by the logged-in user.
    """
    applications = VolunteerApplication.objects.filter(
        volunteer=request.user
    ).select_related('event__organization', 'event__organizer_club')

    return render(request, 'operations/my_applications.html', {
        'applications': applications,
    })


@login_required
def withdraw_application_view(request, app_id):
    """
    Allow a volunteer to withdraw a pending application.
    """
    application = get_object_or_404(
        VolunteerApplication,
        pk=app_id,
        volunteer=request.user,
        status='PENDING'
    )
    application.status = 'WITHDRAWN'
    application.save()
    messages.info(request, f'Application for "{application.event.title}" has been withdrawn.')
    return redirect('operations:my_applications')


@login_required
def event_applications_list_view(request, event_id):
    """
    Organizer view of all volunteer applications for a specific event.
    Restricted to authorized event managers.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to view volunteer applications for this event.")

    status_filter = request.GET.get('status', '').strip().upper()
    applications = event.volunteer_applications.select_related('volunteer__profile').all()

    if status_filter in ['PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN']:
        applications = applications.filter(status=status_filter)

    return render(request, 'operations/application_list.html', {
        'event': event,
        'applications': applications,
        'status_filter': status_filter,
    })


@login_required
def application_detail_view(request, event_id, app_id):
    """
    Detailed inspection of a volunteer application.
    Accessible by the applicant or authorized event managers.
    """
    event = get_object_or_404(Event, pk=event_id)
    application = get_object_or_404(
        VolunteerApplication.objects.select_related('volunteer__profile', 'event'),
        pk=app_id,
        event=event
    )

    is_manager = can_manage_event(request.user, event)
    if not is_manager and application.volunteer_id != request.user.pk:
        raise PermissionDenied("You do not have permission to view this application.")

    return render(request, 'operations/application_detail.html', {
        'event': event,
        'application': application,
        'is_manager': is_manager,
    })


@login_required
def review_application_view(request, event_id, app_id):
    """
    Approve or reject a volunteer application.
    Restricted to authorized event managers.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to review applications for this event.")

    application = get_object_or_404(VolunteerApplication, pk=app_id, event=event)

    action = request.POST.get('action')
    if action == 'approve':
        application.status = 'APPROVED'
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.save()
        messages.success(request, f'Application for {application.volunteer.username} has been Approved!')
    elif action == 'reject':
        application.status = 'REJECTED'
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.save()
        messages.warning(request, f'Application for {application.volunteer.username} has been Rejected.')

    return redirect('operations:event_applications_list', event_id=event.pk)


# ==============================================================================
# Volunteer Availability
# ==============================================================================

@login_required
def availability_list_view(request):
    """
    View calendar date-wise availability slots logged by the volunteer.
    """
    availabilities = VolunteerAvailability.objects.filter(
        volunteer=request.user
    ).order_by('date', 'start_time')

    return render(request, 'operations/availability_list.html', {
        'availabilities': availabilities,
    })


@login_required
def availability_add_view(request):
    """
    Log a new date/time availability slot.
    """
    if request.method == 'POST':
        form = VolunteerAvailabilityForm(request.POST)
        if form.is_valid():
            slot = form.save(commit=False)
            slot.volunteer = request.user
            try:
                slot.save()
                messages.success(request, f'Availability on {slot.date} logged successfully.')
                return redirect('operations:availability_list')
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please check the slot timings and errors below.')
    else:
        form = VolunteerAvailabilityForm()

    return render(request, 'operations/availability_form.html', {
        'form': form,
        'title': 'Add Availability Slot',
        'is_edit': False,
    })


@login_required
def availability_edit_view(request, avail_id):
    """
    Edit an existing availability slot belonging to the logged-in volunteer.
    """
    slot = get_object_or_404(VolunteerAvailability, pk=avail_id, volunteer=request.user)

    if request.method == 'POST':
        form = VolunteerAvailabilityForm(request.POST, instance=slot)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, 'Availability updated successfully.')
                return redirect('operations:availability_list')
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = VolunteerAvailabilityForm(instance=slot)

    return render(request, 'operations/availability_form.html', {
        'form': form,
        'slot': slot,
        'title': f'Edit Availability ({slot.date})',
        'is_edit': True,
    })


@login_required
def availability_delete_view(request, avail_id):
    """
    Delete an availability slot belonging to the logged-in volunteer.
    """
    slot = get_object_or_404(VolunteerAvailability, pk=avail_id, volunteer=request.user)
    slot.delete()
    messages.info(request, 'Availability slot removed.')
    return redirect('operations:availability_list')


# ==============================================================================
# Volunteer Assignments & Conflict Validation
# ==============================================================================

@login_required
def my_assignments_view(request):
    """
    List assignments assigned to the logged-in volunteer.
    """
    assignments = VolunteerAssignment.objects.filter(
        volunteer=request.user
    ).select_related('event__organization', 'event__organizer_club', 'assigned_by').order_by('start_date')

    return render(request, 'operations/assignment_list.html', {
        'assignments': assignments,
    })


@login_required
def assignment_detail_view(request, assignment_id):
    """
    Detailed inspection of a specific assignment.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event__organization', 'volunteer__profile', 'assigned_by'),
        pk=assignment_id
    )
    is_manager = can_manage_event(request.user, assignment.event)
    if not is_manager and assignment.volunteer_id != request.user.pk:
        raise PermissionDenied("You do not have permission to view this assignment.")

    return render(request, 'operations/assignment_detail.html', {
        'assignment': assignment,
        'is_manager': is_manager,
    })


@login_required
def respond_assignment_view(request, assignment_id):
    """
    Allow volunteer to confirm or decline an assignment.
    """
    assignment = get_object_or_404(
        VolunteerAssignment,
        pk=assignment_id,
        volunteer=request.user,
        status='ASSIGNED'
    )
    action = request.POST.get('action')
    if action == 'confirm':
        assignment.status = 'CONFIRMED'
        assignment.save()
        messages.success(request, f'You have Confirmed your assignment for "{assignment.assigned_role}"!')
    elif action == 'decline':
        assignment.status = 'DECLINED'
        assignment.save()
        messages.info(request, f'You have Declined the assignment for "{assignment.assigned_role}".')

    return redirect('operations:my_assignments')


@login_required
def cancel_assignment_view(request, assignment_id):
    """
    Allow an authorized manager to cancel a volunteer assignment.
    """
    assignment = get_object_or_404(VolunteerAssignment, pk=assignment_id)
    if not can_manage_event(request.user, assignment.event):
        raise PermissionDenied("You are not authorized to cancel this assignment.")

    assignment.status = 'CANCELLED'
    assignment.save()
    messages.warning(request, f'Assignment for {assignment.volunteer.username} has been Cancelled.')
    return redirect('events:event_detail', pk=assignment.event.pk)


@login_required
def assign_volunteer_view(request, event_id):
    """
    Assign an approved volunteer to a specific role and shift.
    Restricted to authorized event managers.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to assign volunteers for this event.")

    preselected_volunteer_id = request.GET.get('volunteer_id')
    preselected_user = None
    if preselected_volunteer_id:
        preselected_user = get_object_or_404(User, pk=preselected_volunteer_id)

    if request.method == 'POST':
        form = VolunteerAssignmentForm(event=event, data=request.POST)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.event = event
            assignment.assigned_by = request.user
            assignment.status = 'ASSIGNED'
            try:
                assignment.save()
                messages.success(request, f'Assigned {assignment.volunteer.username} as "{assignment.assigned_role}"!')
                return redirect('events:event_detail', pk=event.pk)
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the schedule or assignment errors below.')
    else:
        form = VolunteerAssignmentForm(event=event, preselected_volunteer=preselected_user)

    return render(request, 'operations/assignment_form.html', {
        'form': form,
        'event': event,
        'preselected_user': preselected_user,
    })


# ==============================================================================
# Backup Volunteer Pool
# ==============================================================================

@login_required
def backup_volunteers_view(request, event_id):
    """
    Identifies and presents eligible backup volunteers for an event.
    Filters approved applicants who are NOT currently assigned during this event's window
    and do NOT have overlapping active/confirmed assignments in any other event.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to access the backup volunteer pool for this event.")

    # Event timeframe
    ev_start_dt = datetime.datetime.combine(event.start_date, event.start_time)
    ev_end_dt = datetime.datetime.combine(event.end_date, event.end_time)

    # 1. Approved applicants for this event
    approved_apps = VolunteerApplication.objects.filter(
        event=event,
        status='APPROVED'
    ).select_related('volunteer__profile')

    # 2. Check for each approved volunteer if they are free during this window
    eligible_volunteers = []
    for app in approved_apps:
        v = app.volunteer

        # Check if already assigned to this event
        assigned_to_this = VolunteerAssignment.objects.filter(
            event=event,
            volunteer=v,
            status__in=['ASSIGNED', 'CONFIRMED']
        ).exists()
        if assigned_to_this:
            continue

        # Check if has overlapping assignment in ANY event
        active_assignments = VolunteerAssignment.objects.filter(
            volunteer=v,
            status__in=['ASSIGNED', 'CONFIRMED']
        )
        has_conflict = False
        for a in active_assignments:
            a_start_dt = datetime.datetime.combine(a.start_date, a.start_time)
            a_end_dt = datetime.datetime.combine(a.end_date, a.end_time)
            if ev_start_dt < a_end_dt and a_start_dt < ev_end_dt:
                has_conflict = True
                break

        if not has_conflict:
            # Query availability notes or logged slot for this date
            avail_slots = VolunteerAvailability.objects.filter(
                volunteer=v,
                date__range=[event.start_date, event.end_date]
            )
            eligible_volunteers.append({
                'volunteer': v,
                'application': app,
                'availabilities': avail_slots,
            })

    return render(request, 'operations/backup_volunteers.html', {
        'event': event,
        'eligible_volunteers': eligible_volunteers,
    })


# ==============================================================================
# Team Management Views
# ==============================================================================

@login_required
def team_list_view(request, event_id):
    """
    List all operational teams for a given event, including active members and task counts.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    teams = event.teams.select_related('team_lead').prefetch_related('memberships', 'tasks').all()

    can_manage = can_manage_team_structure(request.user, event)

    return render(request, 'operations/team_list.html', {
        'event': event,
        'teams': teams,
        'can_manage': can_manage,
    })


@login_required
def team_create_view(request, event_id):
    """
    Create a new operational team under an event.
    Restricted to Organization Admins and Event Managers.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_manage_team_structure(request.user, event):
        raise PermissionDenied("You do not have permission to create teams for this event.")

    if request.method == 'POST':
        form = TeamForm(event=event, data=request.POST)
        if form.is_valid():
            team = form.save(commit=False)
            team.event = event
            team.save()
            messages.success(request, f"Team '{team.name}' has been created successfully.")
            return redirect('operations:team_detail', team_id=team.id)
    else:
        form = TeamForm(event=event)

    return render(request, 'operations/team_form.html', {
        'form': form,
        'event': event,
        'is_edit': False,
    })


@login_required
def team_detail_view(request, team_id):
    """
    Detailed view of a team: members, assigned tasks, and operational summary.
    """
    team = get_object_or_404(
        Team.objects.select_related('event__organization', 'team_lead'),
        pk=team_id
    )
    can_manage_structure = can_manage_team_structure(request.user, team)
    can_manage_tasks = can_manage_team_tasks(request.user, team)
    is_member = is_team_member(request.user, team)

    # Active and inactive members
    active_members = team.memberships.filter(is_active=True).select_related('volunteer__profile')
    inactive_members = team.memberships.filter(is_active=False).select_related('volunteer__profile')

    # Tasks breakdown
    tasks = team.tasks.select_related('assigned_to', 'assigned_by').all()
    pending_tasks = tasks.filter(status='PENDING')
    in_progress_tasks = tasks.filter(status='IN_PROGRESS')
    completed_tasks = tasks.filter(status='COMPLETED')
    blocked_tasks = tasks.filter(status='BLOCKED')

    return render(request, 'operations/team_detail.html', {
        'team': team,
        'event': team.event,
        'active_members': active_members,
        'inactive_members': inactive_members,
        'tasks': tasks,
        'pending_tasks': pending_tasks,
        'in_progress_tasks': in_progress_tasks,
        'completed_tasks': completed_tasks,
        'blocked_tasks': blocked_tasks,
        'can_manage_structure': can_manage_structure,
        'can_manage_tasks': can_manage_tasks,
        'is_member': is_member,
    })


@login_required
def team_edit_view(request, team_id):
    """
    Edit operational team details (name, description, team lead).
    Restricted to Organization Admins and Event Managers.
    """
    team = get_object_or_404(Team.objects.select_related('event'), pk=team_id)
    if not can_manage_team_structure(request.user, team):
        raise PermissionDenied("You do not have permission to edit this team.")

    if request.method == 'POST':
        form = TeamForm(event=team.event, instance=team, data=request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f"Team '{team.name}' updated successfully.")
            return redirect('operations:team_detail', team_id=team.id)
    else:
        form = TeamForm(event=team.event, instance=team)

    return render(request, 'operations/team_form.html', {
        'form': form,
        'team': team,
        'event': team.event,
        'is_edit': True,
    })


@login_required
def team_toggle_status_view(request, team_id):
    """
    Toggle whether an operational team is active or inactive.
    """
    team = get_object_or_404(Team, pk=team_id)
    if not can_manage_team_structure(request.user, team):
        raise PermissionDenied("You do not have permission to modify this team.")

    if request.method == 'POST':
        team.is_active = not team.is_active
        team.save()
        status_str = "activated" if team.is_active else "deactivated"
        messages.success(request, f"Team '{team.name}' has been {status_str}.")

    return redirect('operations:team_detail', team_id=team.id)


@login_required
def team_members_view(request, team_id):
    """
    List and manage members in an operational team.
    """
    team = get_object_or_404(Team.objects.select_related('event'), pk=team_id)
    can_manage = can_manage_team_structure(request.user, team)
    active_members = team.memberships.filter(is_active=True).select_related('volunteer__profile')
    inactive_members = team.memberships.filter(is_active=False).select_related('volunteer__profile')

    return render(request, 'operations/team_members.html', {
        'team': team,
        'event': team.event,
        'active_members': active_members,
        'inactive_members': inactive_members,
        'can_manage': can_manage,
    })


@login_required
def team_add_member_view(request, team_id):
    """
    Add an approved volunteer to a team.
    Restricted to Organization Admins and Event Managers.
    """
    team = get_object_or_404(Team.objects.select_related('event'), pk=team_id)
    if not can_manage_team_structure(request.user, team):
        raise PermissionDenied("You do not have permission to add members to this team.")

    if request.method == 'POST':
        form = TeamMembershipForm(team=team, data=request.POST)
        if form.is_valid():
            membership = form.save(commit=False)
            membership.team = team
            membership.is_active = True
            membership.save()
            messages.success(request, f"{membership.volunteer.username} has been added to {team.name}.")
            return redirect('operations:team_members', team_id=team.id)
    else:
        form = TeamMembershipForm(team=team)

    return render(request, 'operations/team_membership_form.html', {
        'form': form,
        'team': team,
        'event': team.event,
    })


@login_required
def team_remove_member_view(request, team_id, membership_id):
    """
    Soft-remove a volunteer from a team by setting is_active=False.
    Preserves historical task logs and contributions.
    """
    team = get_object_or_404(Team, pk=team_id)
    if not can_manage_team_structure(request.user, team):
        raise PermissionDenied("You do not have permission to remove members from this team.")

    membership = get_object_or_404(TeamMembership, pk=membership_id, team=team)

    if request.method == 'POST':
        membership.is_active = False
        membership.save()

        # If user was the designated team_lead on Team model, clear that reference
        if team.team_lead_id == membership.volunteer_id:
            team.team_lead = None
            team.save()

        messages.success(
            request,
            f"{membership.volunteer.username} has been removed from {team.name}. Their historical tasks are retained."
        )
        return redirect('operations:team_members', team_id=team.id)

    return render(request, 'operations/team_member_confirm_remove.html', {
        'team': team,
        'membership': membership,
    })


# ==============================================================================
# Task Management Views
# ==============================================================================

@login_required
def task_list_view(request, team_id):
    """
    List all tasks belonging to an operational team with optional status filtering.
    """
    team = get_object_or_404(Team.objects.select_related('event'), pk=team_id)
    status_filter = request.GET.get('status')

    tasks = team.tasks.select_related('assigned_to', 'assigned_by').all()
    if status_filter in ['PENDING', 'IN_PROGRESS', 'COMPLETED', 'BLOCKED']:
        tasks = tasks.filter(status=status_filter)

    can_manage = can_manage_team_tasks(request.user, team)

    return render(request, 'operations/task_list.html', {
        'team': team,
        'event': team.event,
        'tasks': tasks,
        'status_filter': status_filter,
        'can_manage': can_manage,
    })


@login_required
def task_create_view(request, team_id):
    """
    Create and delegate a new task within a team.
    Allowed for Event Managers and Team Leads.
    """
    team = get_object_or_404(Team.objects.select_related('event'), pk=team_id)
    if not can_manage_team_tasks(request.user, team):
        raise PermissionDenied("You do not have permission to create tasks for this team.")

    if request.method == 'POST':
        form = TaskForm(team=team, data=request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.event = team.event
            task.team = team
            task.assigned_by = request.user
            task.save()
            messages.success(request, f"Task '{task.title}' created and assigned successfully.")
            return redirect('operations:task_detail', task_id=task.id)
    else:
        form = TaskForm(team=team)

    return render(request, 'operations/task_form.html', {
        'form': form,
        'team': team,
        'event': team.event,
        'is_edit': False,
    })


@login_required
def task_detail_view(request, task_id):
    """
    Detailed view of a task including instructions, assignment, timeline, and status updater.
    """
    task = get_object_or_404(
        Task.objects.select_related('event', 'team', 'assigned_to__profile', 'assigned_by'),
        pk=task_id
    )
    can_manage = can_manage_team_tasks(request.user, task.team)
    can_update = can_update_task_status(request.user, task)
    status_form = TaskStatusUpdateForm(instance=task)

    return render(request, 'operations/task_detail.html', {
        'task': task,
        'team': task.team,
        'event': task.event,
        'can_manage': can_manage,
        'can_update': can_update,
        'status_form': status_form,
    })


@login_required
def task_edit_view(request, task_id):
    """
    Edit task details (title, description, assignee, priority, due date).
    Allowed for Event Managers and Team Leads.
    """
    task = get_object_or_404(Task.objects.select_related('team__event'), pk=task_id)
    if not can_manage_team_tasks(request.user, task.team):
        raise PermissionDenied("You do not have permission to edit this task.")

    if request.method == 'POST':
        form = TaskForm(team=task.team, instance=task, data=request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f"Task '{task.title}' updated successfully.")
            return redirect('operations:task_detail', task_id=task.id)
    else:
        form = TaskForm(team=task.team, instance=task)

    return render(request, 'operations/task_form.html', {
        'form': form,
        'task': task,
        'team': task.team,
        'event': task.event,
        'is_edit': True,
    })


@login_required
def task_update_status_view(request, task_id):
    """
    Allow assigned volunteers, Team Leads, and Event Managers to update task progress.
    Tracks completion timestamp automatically.
    """
    task = get_object_or_404(Task.objects.select_related('team'), pk=task_id)
    if not can_update_task_status(request.user, task):
        raise PermissionDenied("You do not have permission to update the status of this task.")

    if request.method == 'POST':
        form = TaskStatusUpdateForm(data=request.POST, instance=task)
        if form.is_valid():
            form.save()
            messages.success(request, f"Task '{task.title}' status changed to {task.get_status_display()}.")

    return redirect('operations:task_detail', task_id=task.id)


@login_required
def my_tasks_view(request):
    """
    Personal task dashboard for volunteers.
    Lists all tasks assigned to the authenticated user across events and teams.
    """
    tasks = Task.objects.filter(
        assigned_to=request.user
    ).select_related('event', 'team', 'assigned_by').order_by('due_date', '-created_at')

    status_filter = request.GET.get('status')
    if status_filter in ['PENDING', 'IN_PROGRESS', 'COMPLETED', 'BLOCKED']:
        tasks = tasks.filter(status=status_filter)

    pending_count = Task.objects.filter(assigned_to=request.user, status='PENDING').count()
    in_progress_count = Task.objects.filter(assigned_to=request.user, status='IN_PROGRESS').count()
    completed_count = Task.objects.filter(assigned_to=request.user, status='COMPLETED').count()
    blocked_count = Task.objects.filter(assigned_to=request.user, status='BLOCKED').count()

    return render(request, 'operations/my_tasks.html', {
        'tasks': tasks,
        'status_filter': status_filter,
        'pending_count': pending_count,
        'in_progress_count': in_progress_count,
        'completed_count': completed_count,
        'blocked_count': blocked_count,
    })


@login_required
def event_team_dashboard_view(request, event_id):
    """
    High-level operational overview of all teams and task completion progress for an event.
    Accessible to Event Managers and Organization Admins.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_manage_team_structure(request.user, event):
        raise PermissionDenied("You do not have permission to view the team dashboard for this event.")

    teams = event.teams.select_related('team_lead').prefetch_related('memberships', 'tasks').all()

    # Aggregate metrics across the entire event
    event_tasks = event.tasks.all()
    total_tasks = event_tasks.count()
    completed_tasks = event_tasks.filter(status='COMPLETED').count()
    in_progress_tasks = event_tasks.filter(status='IN_PROGRESS').count()
    pending_tasks = event_tasks.filter(status='PENDING').count()
    blocked_tasks = event_tasks.filter(status='BLOCKED').count()

    completion_percentage = int((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

    team_data = []
    for t in teams:
        t_tasks = t.tasks.all()
        t_total = t_tasks.count()
        t_done = t_tasks.filter(status='COMPLETED').count()
        t_pct = int((t_done / t_total) * 100) if t_total > 0 else 0
        team_data.append({
            'team': t,
            'member_count': t.memberships.filter(is_active=True).count(),
            'total_tasks': t_total,
            'completed_tasks': t_done,
            'completion_pct': t_pct,
        })

    return render(request, 'operations/team_dashboard.html', {
        'event': event,
        'teams': teams,
        'team_data': team_data,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'pending_tasks': pending_tasks,
        'blocked_tasks': blocked_tasks,
        'completion_percentage': completion_percentage,
    })


# ==============================================================================
# Attendance Management Views
# ==============================================================================

@login_required
def attendance_dashboard_view(request):
    """
    Manager overview of attendance across events.
    Displays metrics per event (assignments, present, late, absent, not marked).
    """
    all_events = Event.objects.select_related('organization').all()
    managed_events = [e for e in all_events if can_view_event_attendance(request.user, e)]

    events_summary = []
    for ev in managed_events:
        total_assignments = ev.volunteer_assignments.filter(status__in=['ASSIGNED', 'CONFIRMED']).count()
        records = Attendance.objects.filter(event=ev)
        present_count = records.filter(status='PRESENT').count()
        late_count = records.filter(status='LATE').count()
        absent_count = records.filter(status='ABSENT').count()
        not_marked_count = max(0, total_assignments - (present_count + late_count + absent_count))

        events_summary.append({
            'event': ev,
            'total_assignments': total_assignments,
            'present_count': present_count,
            'late_count': late_count,
            'absent_count': absent_count,
            'not_marked_count': not_marked_count,
        })

    return render(request, 'operations/attendance_dashboard.html', {
        'events_summary': events_summary,
    })


@login_required
def event_attendance_view(request, event_id):
    """
    Detailed event-level attendance roster with filters (status, team, date).
    Enforces authorization check (Event Managers and Team Leads).
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_view_event_attendance(request.user, event):
        raise PermissionDenied("You do not have permission to view attendance for this event.")

    can_manage = can_manage_event_attendance(request.user, event)

    status_filter = request.GET.get('status')
    team_filter = request.GET.get('team')
    date_filter = request.GET.get('date')

    # All attendance records for this event
    records = Attendance.objects.filter(event=event).select_related(
        'volunteer__profile', 'volunteer_assignment', 'marked_by'
    )

    if status_filter in ['PRESENT', 'LATE', 'ABSENT', 'NOT_MARKED']:
        records = records.filter(status=status_filter)

    if date_filter:
        records = records.filter(attendance_date=date_filter)

    # Active assignments for computing not-marked
    active_assignments = event.volunteer_assignments.filter(status__in=['ASSIGNED', 'CONFIRMED']).select_related('volunteer')
    total_active_assigned = active_assignments.count()

    present_count = Attendance.objects.filter(event=event, status='PRESENT').count()
    late_count = Attendance.objects.filter(event=event, status='LATE').count()
    absent_count = Attendance.objects.filter(event=event, status='ABSENT').count()
    not_marked_count = max(0, total_active_assigned - (present_count + late_count + absent_count))

    teams = event.teams.filter(is_active=True)

    return render(request, 'operations/event_attendance.html', {
        'event': event,
        'records': records,
        'teams': teams,
        'status_filter': status_filter,
        'team_filter': team_filter,
        'date_filter': date_filter,
        'total_active_assigned': total_active_assigned,
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'not_marked_count': not_marked_count,
        'can_manage': can_manage,
    })


@login_required
def generate_absent_records_view(request, event_id):
    """
    Manager action to generate ABSENT records for assignments whose attendance window has closed
    without a check-in. Preserves existing Present, Late, or manually corrected records.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event_attendance(request.user, event):
        raise PermissionDenied("You do not have permission to generate absent records for this event.")

    if request.method == 'POST':
        count = generate_absent_records(event, manager_user=request.user)
        messages.success(request, f"Generated {count} absent attendance records for closed attendance windows.")

    return redirect('operations:event_attendance', event_id=event.id)


@login_required
def attendance_detail_view(request, attendance_id):
    """
    View detailed individual attendance record.
    Accessible to the volunteer owner, Team Leads, and Event Managers.
    """
    record = get_object_or_404(
        Attendance.objects.select_related('event__organization', 'volunteer__profile', 'volunteer_assignment', 'marked_by'),
        pk=attendance_id
    )

    is_owner = record.volunteer_id == request.user.id
    can_manage = can_manage_event_attendance(request.user, record.event)
    can_view = is_owner or can_view_event_attendance(request.user, record.event)

    if not can_view:
        raise PermissionDenied("You do not have permission to view this attendance record.")

    return render(request, 'operations/attendance_detail.html', {
        'record': record,
        'event': record.event,
        'is_owner': is_owner,
        'can_manage': can_manage,
    })


@login_required
def attendance_correction_view(request, attendance_id):
    """
    Form for authorized event managers to correct check-in/out timestamps or status.
    A mandatory justification reason is required.
    """
    record = get_object_or_404(
        Attendance.objects.select_related('event', 'volunteer'),
        pk=attendance_id
    )
    if not can_manage_event_attendance(request.user, record.event):
        raise PermissionDenied("You do not have permission to correct attendance records for this event.")

    if request.method == 'POST':
        form = AttendanceCorrectionForm(data=request.POST, instance=record)
        if form.is_valid():
            corrected = form.save(commit=False)
            corrected.marked_by = request.user
            corrected.save()
            messages.success(request, f"Attendance record for {record.volunteer.username} successfully updated.")
            return redirect('operations:attendance_detail', attendance_id=record.id)
    else:
        form = AttendanceCorrectionForm(instance=record)

    return render(request, 'operations/attendance_correction.html', {
        'form': form,
        'record': record,
        'event': record.event,
    })


@login_required
def volunteer_checkin_view(request, assignment_id):
    """
    Volunteer check-in action.
    Validates ownership, scheduled date, and configured check-in window.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer'),
        pk=assignment_id
    )

    if assignment.volunteer_id != request.user.id and not request.user.is_superuser:
        raise PermissionDenied("You cannot check in for another volunteer's assignment.")

    if request.method == 'POST':
        try:
            attendance = check_in_volunteer(assignment, request.user)
            messages.success(
                request,
                f"Successfully checked in for '{assignment.assigned_role}' at {attendance.check_in_time.strftime('%H:%M:%S')}. "
                f"Status: {attendance.get_status_display()}."
            )
            return redirect('operations:my_attendance')
        except ValidationError as e:
            messages.error(request, e.message if hasattr(e, 'message') else str(e))
            return redirect('operations:my_attendance')

    window_start_dt, scheduled_start_dt, scheduled_end_dt, window_end_dt = get_assignment_window(assignment)

    return render(request, 'operations/volunteer_checkin.html', {
        'assignment': assignment,
        'event': assignment.event,
        'window_start_dt': window_start_dt,
        'scheduled_start_dt': scheduled_start_dt,
        'scheduled_end_dt': scheduled_end_dt,
        'window_end_dt': window_end_dt,
    })


@login_required
def volunteer_checkout_view(request, assignment_id):
    """
    Volunteer check-out action.
    Validates that volunteer has previously checked in and check-out is later than check-in.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer'),
        pk=assignment_id
    )

    if assignment.volunteer_id != request.user.id and not request.user.is_superuser:
        raise PermissionDenied("You cannot check out for another volunteer's assignment.")

    if request.method == 'POST':
        try:
            attendance = check_out_volunteer(assignment, request.user)
            messages.success(
                request,
                f"Successfully checked out for '{assignment.assigned_role}' at {attendance.check_out_time.strftime('%H:%M:%S')}."
            )
        except ValidationError as e:
            messages.error(request, e.message if hasattr(e, 'message') else str(e))

    return redirect('operations:my_attendance')


@login_required
def my_attendance_history_view(request):
    """
    Personal attendance history page for the authenticated volunteer.
    Shows current eligible active assignments (with check-in/out buttons) and historical attendance logs.
    """
    user = request.user
    now_date = timezone.now().date()

    # Active assignments
    active_assignments = VolunteerAssignment.objects.filter(
        volunteer=user,
        status__in=['ASSIGNED', 'CONFIRMED']
    ).select_related('event__organization').order_by('start_date')

    # Existing attendance records for user
    records = Attendance.objects.filter(
        volunteer=user
    ).select_related('event__organization', 'volunteer_assignment').order_by('-attendance_date', '-created_at')

    # Map assignment id to today's attendance record
    today_records = {r.volunteer_assignment_id: r for r in records if r.attendance_date == now_date}

    assignment_cards = []
    for a in active_assignments:
        att = today_records.get(a.id)
        assignment_cards.append({
            'assignment': a,
            'attendance': att,
            'is_today': a.start_date <= now_date <= (a.end_date or a.start_date),
        })

    return render(request, 'operations/volunteer_attendance_history.html', {
        'assignment_cards': assignment_cards,
        'records': records,
        'now_date': now_date,
    })


