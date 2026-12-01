"""
Views for Accounts & Authentication module in EventGrid.
Handles authentication, profiles, role-based dashboard, and Admin user management.
"""
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import (
    UserRegistrationForm,
    UserLoginForm,
    UserProfileEditForm,
    AdminUserCreateForm,
    AdminUserEditForm,
)
from .models import UserProfile, VolunteerProfile
from .permissions import (
    get_user_role,
    is_admin_user,
    is_manager_user,
    is_volunteer_user,
    is_student_user,
    admin_required,
    manager_required,
)
from events.models import Event, EventRegistration, EventUpdate
from operations.models import VolunteerAssignment, VolunteerAvailability, Attendance


def register_view(request):
    """
    Handle student account registration.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'Account created for {user.username}! You can now sign in.')
            return redirect('accounts:login')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = UserRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    """
    Handle user login via username or email.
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
    Log out authenticated user.
    """
    if request.user.is_authenticated:
        auth_logout(request)
        messages.info(request, 'You have been logged out.')
    return redirect('accounts:login')


@login_required
def profile_view(request):
    """
    Display current user's profile, including Volunteer ID and skills if volunteer.
    """
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    volunteer_profile = getattr(request.user, 'volunteer_profile', None)

    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'volunteer_profile': volunteer_profile,
    })


@login_required
def edit_profile_view(request):
    """
    Edit personal info (and skills if volunteer).
    """
    if request.method == 'POST':
        form = UserProfileEditForm(
            user=request.user,
            data=request.POST,
            files=request.FILES
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('accounts:profile')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = UserProfileEditForm(user=request.user)

    return render(request, 'accounts/edit_profile.html', {'form': form})


@login_required
def change_password_view(request):
    """
    Change user password.
    """
    if request.method == 'POST':
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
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
    Primary workspace dashboard dynamically serving exactly the 4 roles:
    - Admin
    - Manager
    - Volunteer
    - User/Student
    """
    user = request.user
    role = get_user_role(user)
    today = timezone.now().date()
    profile, _ = UserProfile.objects.get_or_create(user=user)

    context = {
        'profile': profile,
        'role': role,
        'is_admin': is_admin_user(user),
        'is_manager': is_manager_user(user),
        'is_volunteer': is_volunteer_user(user),
        'is_student': is_student_user(user),
        'today': today,
    }

    # 1. ADMIN DASHBOARD
    if context['is_admin']:
        total_users = User.objects.count()
        total_managers = UserProfile.objects.filter(role='MANAGER').count()
        total_volunteers = UserProfile.objects.filter(role='VOLUNTEER').count()
        total_students = UserProfile.objects.filter(role='STUDENT').count()
        total_events = Event.objects.count()
        total_registrations = EventRegistration.objects.filter(status='REGISTERED').count()
        total_assignments = VolunteerAssignment.objects.count()
        total_attendances = Attendance.objects.count()

        recent_events = Event.objects.order_by('-created_at')[:5]
        recent_users = User.objects.select_related('profile').order_by('-date_joined')[:5]

        context.update({
            'admin_total_users': total_users,
            'admin_total_managers': total_managers,
            'admin_total_volunteers': total_volunteers,
            'admin_total_students': total_students,
            'admin_total_events': total_events,
            'admin_total_registrations': total_registrations,
            'admin_total_assignments': total_assignments,
            'admin_total_attendances': total_attendances,
            'recent_events': recent_events,
            'recent_users': recent_users,
        })

    # 2. MANAGER DASHBOARD
    elif context['is_manager']:
        my_events = Event.objects.filter(created_by=user).order_by('-start_date')
        my_events_count = my_events.count()
        my_event_ids = my_events.values_list('id', flat=True)

        mgr_registrations_count = EventRegistration.objects.filter(event_id__in=my_event_ids, status='REGISTERED').count()
        mgr_assignments = VolunteerAssignment.objects.filter(event_id__in=my_event_ids).select_related('volunteer', 'event')
        mgr_assignments_count = mgr_assignments.count()
        mgr_attendances_count = Attendance.objects.filter(event_id__in=my_event_ids).count()
        recent_updates = EventUpdate.objects.filter(event_id__in=my_event_ids).select_related('event')[:4]

        context.update({
            'my_events': my_events[:5],
            'my_events_count': my_events_count,
            'mgr_registrations_count': mgr_registrations_count,
            'mgr_assignments_count': mgr_assignments_count,
            'mgr_attendances_count': mgr_attendances_count,
            'recent_updates': recent_updates,
        })

    # 3. VOLUNTEER DASHBOARD
    elif context['is_volunteer']:
        vol_profile = getattr(user, 'volunteer_profile', None)
        active_shifts = VolunteerAssignment.objects.filter(
            volunteer=user,
            status__in=['ASSIGNED', 'CONFIRMED']
        ).select_related('event').order_by('start_date')

        completed_shifts = VolunteerAssignment.objects.filter(
            volunteer=user,
            status='COMPLETED'
        ).select_related('event').order_by('-end_date')

        availabilities = VolunteerAvailability.objects.filter(volunteer=user).order_by('-date')[:3]
        attendances = Attendance.objects.filter(volunteer=user).select_related('event').order_by('-attendance_date')[:5]

        # Calculate service hours
        user_attendances = Attendance.objects.filter(volunteer=user)
        total_vol_hours = 0.0
        for att in user_attendances:
            if att.check_in_time and att.check_out_time:
                total_vol_hours += (att.check_out_time - att.check_in_time).total_seconds() / 3600.0

        context.update({
            'volunteer_id': vol_profile.volunteer_id if vol_profile else 'N/A',
            'volunteer_skills': vol_profile.skills if vol_profile else '',
            'active_shifts': active_shifts[:5],
            'completed_shifts_count': completed_shifts.count(),
            'availabilities': availabilities,
            'attendances': attendances,
            'total_service_hours': round(total_vol_hours, 1),
        })

    # 4. USER / STUDENT DASHBOARD
    else:
        registrations = EventRegistration.objects.filter(participant=user).select_related('event')
        upcoming_registrations = registrations.filter(
            event__end_date__gte=today,
            status='REGISTERED'
        ).order_by('event__start_date')

        past_registrations = registrations.filter(
            event__end_date__lt=today,
            status='REGISTERED'
        ).order_by('-event__end_date')

        upcoming_public_events = Event.objects.filter(
            status='PUBLISHED',
            start_date__gte=today
        ).order_by('start_date')[:4]

        context.update({
            'upcoming_registrations': upcoming_registrations[:5],
            'upcoming_registrations_count': upcoming_registrations.count(),
            'past_registrations': past_registrations[:5],
            'past_registrations_count': past_registrations.count(),
            'upcoming_public_events': upcoming_public_events,
        })

    return render(request, 'accounts/dashboard.html', context)


# Admin User & Role Management Views

@admin_required
def user_list_view(request):
    """
    Admin: View and manage all users with role filtering and search.
    """
    role_filter = request.GET.get('role', '')
    query = request.GET.get('q', '').strip()

    users = User.objects.select_related('profile').all().order_by('-date_joined')

    if role_filter:
        users = users.filter(profile__role=role_filter)
    if query:
        users = users.filter(
            Q(username__icontains=query) |
            Q(email__icontains=query) |
            Q(profile__full_name__icontains=query)
        )

    return render(request, 'accounts/admin/user_list.html', {
        'users': users,
        'selected_role': role_filter,
        'query': query,
    })


@admin_required
def user_edit_view(request, user_id):
    """
    Admin: Edit any user's role, personal info, or active status.
    """
    target_user = get_object_or_404(User, pk=user_id)
    if request.method == 'POST':
        form = AdminUserEditForm(target_user=target_user, data=request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f'User {target_user.username} updated successfully.')
            return redirect('accounts:user_list')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminUserEditForm(target_user=target_user)

    return render(request, 'accounts/admin/user_edit.html', {
        'form': form,
        'target_user': target_user,
    })


@admin_required
def user_delete_view(request, user_id):
    """
    Admin: Delete a user account (cannot delete own account).
    """
    target_user = get_object_or_404(User, pk=user_id)
    if target_user.pk == request.user.pk:
        messages.error(request, 'You cannot delete your own account.')
        return redirect('accounts:user_list')

    if request.method == 'POST':
        username = target_user.username
        target_user.delete()
        messages.success(request, f'User {username} deleted successfully.')
        return redirect('accounts:user_list')

    return render(request, 'accounts/admin/user_confirm_delete.html', {
        'target_user': target_user,
    })


@admin_required
def manager_list_view(request):
    """
    Admin: View all Manager accounts.
    """
    managers = User.objects.filter(profile__role='MANAGER').select_related('profile').order_by('username')
    return render(request, 'accounts/admin/manager_list.html', {
        'managers': managers,
    })


@admin_required
def manager_create_view(request):
    """
    Admin: Create a new Manager account.
    """
    if request.method == 'POST':
        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'Manager {user.username} created successfully.')
            return redirect('accounts:manager_list')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminUserCreateForm(initial={'role': 'MANAGER'})

    return render(request, 'accounts/admin/manager_create.html', {
        'form': form,
    })


@manager_required
def volunteer_list_view(request):
    """
    Admin & Manager: View all Volunteer accounts with system-generated Volunteer ID and skills.
    """
    volunteers = User.objects.filter(
        profile__role='VOLUNTEER'
    ).select_related('profile', 'volunteer_profile').order_by('volunteer_profile__volunteer_id')

    return render(request, 'accounts/admin/volunteer_list.html', {
        'volunteers': volunteers,
        'is_admin': is_admin_user(request.user),
    })


@admin_required
def volunteer_create_view(request):
    """
    Admin: Create a new Volunteer account with system-generated Volunteer ID.
    """
    if request.method == 'POST':
        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'Volunteer {user.username} created successfully.')
            return redirect('accounts:volunteer_list')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminUserCreateForm(initial={'role': 'VOLUNTEER'})

    return render(request, 'accounts/admin/volunteer_create.html', {
        'form': form,
    })


@admin_required
def student_list_view(request):
    """
    Admin: View all Student/User accounts with registration counts.
    """
    students = User.objects.filter(
        profile__role='STUDENT'
    ).select_related('profile').annotate(
        registrations_count=Count('event_registrations')
    ).order_by('username')

    return render(request, 'accounts/admin/student_list.html', {
        'students': students,
    })
