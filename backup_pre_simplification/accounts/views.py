"""
Views for Accounts & Authentication module in EventGrid.
Handles registration, login, logout, profile viewing/editing, password changes, and dashboard.
"""
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.shortcuts import render, redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import UserRegistrationForm, UserLoginForm, UserProfileEditForm
from .models import UserProfile
from events.models import Event, EventRegistration
from notifications.models import Incident, Notification
from operations.models import (
    VolunteerApplication,
    VolunteerAssignment,
    VolunteerAvailability,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from organizations.models import Organization, Department, Club, Membership
from reports.scoping import get_scoped_events


def register_view(request):
    """
    Handle new user account registration.
    Validates credentials, hashes the password, creates the profile, and redirects to login.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'Account created for {user.username}! You can now log in.')
            return redirect('accounts:login')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = UserRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    """
    Handle user login via either username or email address.
    Redirects authenticated users to the dashboard or intended 'next' page.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    redirect_to = request.POST.get('next', request.GET.get('next', ''))

    if request.method == 'POST':
        form = UserLoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth_login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')

            # Safely validate the next redirect target
            if redirect_to and url_has_allowed_host_and_scheme(url=redirect_to, allowed_hosts={request.get_host()}):
                return redirect(redirect_to)
            return redirect('dashboard')
        else:
            messages.error(request, 'Invalid username/email or password.')
    else:
        form = UserLoginForm()

    return render(request, 'accounts/login.html', {
        'form': form,
        'next': redirect_to,
    })


def logout_view(request):
    """
    Handle user logout and redirect to login page with feedback.
    Supports both POST and GET requests for flexibility and ease of use.
    """
    if request.user.is_authenticated:
        auth_logout(request)
        messages.info(request, 'You have been logged out successfully.')
    return redirect('accounts:login')


@login_required
def profile_view(request):
    """
    Display the current authenticated user's profile details.
    """
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, 'accounts/profile.html', {
        'profile': profile,
    })


@login_required
def edit_profile_view(request):
    """
    Allow authenticated users to edit their personal information and upload a profile picture.
    """
    if request.method == 'POST':
        form = UserProfileEditForm(
            user=request.user,
            data=request.POST,
            files=request.FILES
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated successfully.')
            return redirect('accounts:profile')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = UserProfileEditForm(user=request.user)

    return render(request, 'accounts/edit_profile.html', {'form': form})


@login_required
def change_password_view(request):
    """
    Handle password changes using Django's built-in PasswordChangeForm.
    Maintains active session after a successful password update.
    """
    if request.method == 'POST':
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            # Update session hash so the user remains logged in
            update_session_auth_hash(request, user)
            messages.success(request, 'Your password was successfully updated!')
            return redirect('accounts:profile')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = PasswordChangeForm(user=request.user)

    return render(request, 'accounts/change_password.html', {'form': form})


@login_required
def dashboard_view(request):
    """
    Display the primary user dashboard for authenticated members.
    Dynamically renders role-specific interfaces for Platform Super Admin,
    Organization Admin, Manager, Team Lead, Volunteer, and Participant.
    """
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)
    today = timezone.now().date()

    # Active Memberships
    memberships = Membership.objects.filter(
        user=user,
        is_active=True
    ).select_related('organization', 'department', 'club')

    # Determine Active Roles
    is_superuser = user.is_superuser
    admin_memberships = memberships.filter(role='ADMIN')
    is_org_admin = is_superuser or admin_memberships.exists()

    manager_memberships = memberships.filter(role='MANAGER')
    is_manager = is_superuser or is_org_admin or manager_memberships.exists()

    team_memberships = TeamMembership.objects.filter(
        volunteer=user,
        is_active=True
    ).select_related('team', 'team__event')
    lead_team_memberships = team_memberships.filter(role='TEAM_LEAD')
    is_team_lead = (
        is_superuser or
        memberships.filter(role='TEAM_LEAD').exists() or
        lead_team_memberships.exists()
    )

    volunteer_assignments = VolunteerAssignment.objects.filter(volunteer=user).select_related('event')
    is_volunteer = volunteer_assignments.exists() or memberships.filter(role='VOLUNTEER').exists()

    registrations = EventRegistration.objects.filter(participant=user).select_related('event')
    is_participant = (
        registrations.exists() or
        not (is_superuser or is_org_admin or is_manager or is_team_lead or is_volunteer)
    )

    # Initialize Base Context
    context = {
        'profile': profile,
        'is_superuser': is_superuser,
        'is_org_admin': is_org_admin,
        'is_manager': is_manager,
        'is_team_lead': is_team_lead,
        'is_volunteer': is_volunteer,
        'is_participant': is_participant,
        'memberships': memberships,
    }

    # 1. Admin Context (Platform Super Admin & Org Admin)
    if is_org_admin:
        if is_superuser:
            admin_orgs = Organization.objects.all()
            scoped_events_admin = Event.objects.all()
            total_platform_users = User.objects.count()
        else:
            admin_org_ids = admin_memberships.values_list('organization_id', flat=True)
            admin_orgs = Organization.objects.filter(id__in=admin_org_ids)
            scoped_events_admin = Event.objects.filter(organization__in=admin_orgs)
            total_platform_users = User.objects.filter(memberships__organization__in=admin_orgs).distinct().count()

        org_departments_count = Department.objects.filter(organization__in=admin_orgs).count()
        org_clubs_count = Club.objects.filter(organization__in=admin_orgs).count()
        org_managers_count = Membership.objects.filter(
            organization__in=admin_orgs,
            role='MANAGER',
            is_active=True
        ).values('user_id').distinct().count()

        context.update({
            'admin_orgs': admin_orgs[:5],
            'admin_total_orgs': admin_orgs.count(),
            'admin_total_users': total_platform_users,
            'admin_total_events': scoped_events_admin.count(),
            'admin_published_events': scoped_events_admin.filter(status='PUBLISHED').count(),
            'admin_total_volunteers': VolunteerAssignment.objects.filter(
                event__in=scoped_events_admin
            ).values('volunteer_id').distinct().count(),
            'admin_open_incidents': Incident.objects.filter(
                event__in=scoped_events_admin
            ).exclude(status__in=['RESOLVED', 'CLOSED']).count(),
            'org_departments_count': org_departments_count,
            'org_clubs_count': org_clubs_count,
            'org_managers_count': org_managers_count,
            'org_events': scoped_events_admin.order_by('-start_date')[:5],
        })

    # 2. Manager Context
    if is_manager:
        scoped_events_mgr = get_scoped_events(user)
        manager_approved_volunteers = VolunteerAssignment.objects.filter(
            event__in=scoped_events_mgr,
            status__in=['ASSIGNED', 'CONFIRMED']
        ).values('volunteer_id').distinct().count()

        context.update({
            'manager_events': scoped_events_mgr.order_by('-start_date')[:5],
            'manager_events_count': scoped_events_mgr.count(),
            'manager_pending_apps': VolunteerApplication.objects.filter(
                event__in=scoped_events_mgr,
                status='PENDING'
            ).count(),
            'manager_approved_volunteers': manager_approved_volunteers,
            'manager_active_teams': Team.objects.filter(event__in=scoped_events_mgr).count(),
            'manager_incidents': Incident.objects.filter(
                event__in=scoped_events_mgr
            ).order_by('-created_at')[:4],
        })

    # 3. Team Lead Context
    if is_team_lead:
        lead_team_ids = lead_team_memberships.values_list('team_id', flat=True)
        if is_superuser and not lead_team_ids:
            lead_teams = Team.objects.all()[:4]
        else:
            lead_teams = Team.objects.filter(id__in=lead_team_ids).select_related('event')

        lead_tasks = Task.objects.filter(team__in=lead_teams)
        lead_total_tasks = lead_tasks.count()
        lead_completed_tasks = lead_tasks.filter(status='COMPLETED').count()
        lead_task_progress = round((lead_completed_tasks / lead_total_tasks * 100), 1) if lead_total_tasks > 0 else 100.0

        context.update({
            'lead_teams': lead_teams,
            'lead_tasks_pending': lead_tasks.exclude(status='COMPLETED').order_by('due_date')[:5],
            'lead_total_tasks': lead_total_tasks,
            'lead_completed_tasks': lead_completed_tasks,
            'lead_task_progress': lead_task_progress,
            'lead_members_count': TeamMembership.objects.filter(
                team__in=lead_teams,
                is_active=True
            ).values('volunteer_id').distinct().count(),
        })

    # 4. Volunteer Context
    if is_volunteer or volunteer_assignments.exists():
        active_shifts = volunteer_assignments.filter(
            status__in=['ASSIGNED', 'CONFIRMED']
        ).order_by('start_date')[:5]
        assigned_tasks = Task.objects.filter(
            assigned_to=user
        ).exclude(status='COMPLETED').order_by('due_date')[:5]
        recent_attendance = Attendance.objects.filter(
            volunteer=user
        ).select_related('event').order_by('-attendance_date')[:4]

        # Calculate cumulative volunteer service hours
        user_attendances = Attendance.objects.filter(volunteer=user)
        total_vol_hours = 0.0
        for att in user_attendances:
            if att.check_in_time and att.check_out_time:
                total_vol_hours += (att.check_out_time - att.check_in_time).total_seconds() / 3600.0

        context.update({
            'volunteer_active_shifts': active_shifts,
            'volunteer_tasks': assigned_tasks,
            'volunteer_attendance_recent': recent_attendance,
            'volunteer_total_hours': round(total_vol_hours, 1),
            'volunteer_applications_count': VolunteerApplication.objects.filter(volunteer=user).count(),
            'volunteer_availabilities': VolunteerAvailability.objects.filter(volunteer=user).order_by('-date')[:3],
            'volunteer_unread_notifications': Notification.objects.filter(recipient=user, is_read=False).count(),
        })

    # 5. Participant Context (Always accessible for event discovery)
    upcoming_events = Event.objects.filter(
        status='PUBLISHED',
        start_date__gte=today
    ).order_by('start_date')[:4]
    my_regs = registrations.order_by('-registered_at')[:4]
    past_regs = registrations.filter(event__end_date__lt=today).order_by('-event__end_date')[:4]

    context.update({
        'my_registrations': my_regs,
        'upcoming_events': upcoming_events,
        'past_registrations': past_regs,
        'registered_events_count': registrations.filter(status='REGISTERED').count(),
    })

    return render(request, 'accounts/dashboard.html', context)
