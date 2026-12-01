"""
Views for the Volunteer and Operations Management Module in EventGrid.
Handles volunteer management, assignment scheduling, availability,
punch-in/punch-out attendance, and attendance corrections across the 4 roles.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .models import (
    VolunteerAvailability,
    VolunteerAssignment,
    Attendance,
)
from .forms import (
    VolunteerAvailabilityForm,
    VolunteerAssignmentForm,
    AttendanceCorrectionForm,
)
from .dataset_importer import import_volunteers_from_csv, load_dataset_rows
from .ml_recommender import (
    EVENT_CATEGORY_SKILL_HINTS,
    get_model_info,
    recommend_volunteers,
    train_and_save_model,
)
from events.models import Event
from accounts.models import VolunteerProfile
from accounts.permissions import (
    admin_required,
    manager_required,
    volunteer_required,
    can_manage_event,
    is_admin_user,
    is_manager_user,
    is_volunteer_user,
)


# ==============================================================================
# Manager & Admin Views: Volunteer Directory & Assignment
# ==============================================================================

@manager_required
def volunteer_list_view(request):
    """
    Managers and Admins: View list of available volunteers, their skills, and Volunteer IDs.
    """
    volunteers = User.objects.filter(
        Q(profile__role='VOLUNTEER') | Q(volunteer_profile__isnull=False)
    ).select_related('profile', 'volunteer_profile').prefetch_related(
        'volunteer_assignments', 'availabilities'
    ).distinct().order_by('username')

    # Optional search by name, volunteer ID, or skill
    q = request.GET.get('q', '').strip()
    if q:
        volunteers = volunteers.filter(
            Q(username__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(profile__full_name__icontains=q) |
            Q(volunteer_profile__volunteer_id__icontains=q) |
            Q(volunteer_profile__skills__icontains=q)
        )

    return render(request, 'operations/volunteer_list.html', {
        'volunteers': volunteers,
        'search_query': q,
        'total_volunteers_count': VolunteerProfile.objects.count(),
        'dataset_rows_count': len(load_dataset_rows()),
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def volunteer_detail_view(request, user_id):
    """
    Managers and Admins: View volunteer profile, skills, availability calendar, and assignment history.
    """
    volunteer = get_object_or_404(
        User.objects.select_related('profile', 'volunteer_profile'),
        pk=user_id
    )

    availabilities = VolunteerAvailability.objects.filter(volunteer=volunteer).order_by('-date', 'start_time')
    assignments = VolunteerAssignment.objects.filter(volunteer=volunteer).select_related('event', 'assigned_by').order_by('-start_date')
    attendances = Attendance.objects.filter(volunteer=volunteer).select_related('event', 'volunteer_assignment').order_by('-attendance_date')

    return render(request, 'operations/volunteer_detail.html', {
        'volunteer': volunteer,
        'availabilities': availabilities,
        'assignments': assignments,
        'attendances': attendances,
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def event_assign_volunteer_view(request, event_id):
    """
    Managers and Admins: Assign a volunteer to an event with specific role and reporting instructions.
    Enforces server-side schedule overlap validation and prevents duplicate assignments.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to assign volunteers to this event.")

    preselected_volunteer_id = request.GET.get('volunteer')
    preselected_volunteer = None
    if preselected_volunteer_id:
        preselected_volunteer = get_object_or_404(User, pk=preselected_volunteer_id)

    if request.method == 'POST':
        form = VolunteerAssignmentForm(event=event, data=request.POST)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.event = event
            assignment.assigned_by = request.user

            # Check if this volunteer is already assigned to this event
            existing = VolunteerAssignment.objects.filter(event=event, volunteer=assignment.volunteer).first()
            if existing:
                messages.error(request, f"{assignment.volunteer.get_full_name() or assignment.volunteer.username} is already assigned to this event.")
            else:
                try:
                    assignment.clean()
                    assignment.save()
                    messages.success(request, f'Volunteer {assignment.volunteer.username} assigned as "{assignment.assigned_role}" for {event.title}.')
                    return redirect('operations:assignment_list')
                except ValidationError as e:
                    messages.error(request, str(e.message if hasattr(e, 'message') else e))
        else:
            messages.error(request, 'Please correct the errors in the assignment form.')
    else:
        initial = {}
        preselected_role = request.GET.get('role', '').strip()
        if preselected_role:
            initial['assigned_role'] = preselected_role
        form = VolunteerAssignmentForm(event=event, preselected_volunteer=preselected_volunteer, initial=initial)

    suggested_skills = EVENT_CATEGORY_SKILL_HINTS.get(event.category, ['Event Management', 'Registration Management'])
    ml_data = recommend_volunteers(
        total_events=10,
        attend_events=8,
        selected_skills=suggested_skills,
        top_n=5,
        target_event=event,
    )

    return render(request, 'operations/assignment_form.html', {
        'event': event,
        'form': form,
        'title': f'Assign Volunteer to {event.title}',
        'ml_recommendations': ml_data['recommendations'],
        'ml_suggested_skills': suggested_skills,
    })


@manager_required
def assignment_list_view(request):
    """
    Managers and Admins: View all volunteer assignments.
    Managers see assignments for events they manage; Admins see all.
    """
    if is_admin_user(request.user):
        assignments = VolunteerAssignment.objects.select_related(
            'event', 'volunteer', 'volunteer__volunteer_profile', 'assigned_by'
        ).all().order_by('-start_date')
    else:
        assignments = VolunteerAssignment.objects.filter(
            event__created_by=request.user
        ).select_related(
            'event', 'volunteer', 'volunteer__volunteer_profile', 'assigned_by'
        ).order_by('-start_date')

    # Optional filter by event
    event_id = request.GET.get('event')
    if event_id:
        assignments = assignments.filter(event_id=event_id)

    # Optional filter by status
    status = request.GET.get('status')
    if status:
        assignments = assignments.filter(status=status)

    events = Event.objects.all() if is_admin_user(request.user) else Event.objects.filter(created_by=request.user)

    return render(request, 'operations/assignments_list.html', {
        'assignments': assignments,
        'events': events,
        'selected_event': event_id,
        'selected_status': status,
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def assignment_edit_view(request, assignment_id):
    """
    Managers and Admins: Edit an assignment's role, reporting instructions, or dates/times.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer'),
        pk=assignment_id
    )
    if not can_manage_event(request.user, assignment.event):
        raise PermissionDenied("You do not have permission to edit this assignment.")

    if request.method == 'POST':
        form = VolunteerAssignmentForm(event=assignment.event, instance=assignment, data=request.POST)
        if form.is_valid():
            try:
                updated = form.save()
                messages.success(request, f'Assignment for {updated.volunteer.username} updated.')
                return redirect('operations:assignment_list')
            except ValidationError as e:
                messages.error(request, str(e.message if hasattr(e, 'message') else e))
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = VolunteerAssignmentForm(event=assignment.event, instance=assignment)

    return render(request, 'operations/assignment_form.html', {
        'event': assignment.event,
        'form': form,
        'assignment': assignment,
        'title': f'Edit Assignment: {assignment.volunteer.username}',
        'is_edit': True,
    })


@manager_required
def assignment_delete_view(request, assignment_id):
    """
    Managers and Admins: Delete/cancel an assignment.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer'),
        pk=assignment_id
    )
    if not can_manage_event(request.user, assignment.event):
        raise PermissionDenied("You do not have permission to delete this assignment.")

    if request.method == 'POST':
        volunteer_name = assignment.volunteer.username
        event_title = assignment.event.title
        assignment.delete()
        messages.success(request, f'Assignment for {volunteer_name} at {event_title} has been removed.')
        return redirect('operations:assignment_list')

    return render(request, 'operations/assignment_confirm_delete.html', {
        'assignment': assignment,
    })


# ==============================================================================
# Attendance Monitoring & Correction (Admin & Manager)
# ==============================================================================

@manager_required
def event_attendance_list_view(request, event_id):
    """
    Managers and Admins: Monitor volunteer attendance for a specific event.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to view attendance for this event.")

    attendances = Attendance.objects.filter(event=event).select_related(
        'volunteer', 'volunteer__volunteer_profile', 'volunteer_assignment', 'marked_by'
    ).order_by('-attendance_date', 'volunteer__username')

    return render(request, 'operations/attendance_list.html', {
        'event': event,
        'attendances': attendances,
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def all_attendance_list_view(request):
    """
    Admin & Managers: View attendance across events.
    """
    if is_admin_user(request.user):
        attendances = Attendance.objects.select_related(
            'event', 'volunteer', 'volunteer__volunteer_profile', 'volunteer_assignment', 'marked_by'
        ).all().order_by('-attendance_date')
        events = Event.objects.all().order_by('-start_date')
    else:
        attendances = Attendance.objects.filter(
            event__created_by=request.user
        ).select_related(
            'event', 'volunteer', 'volunteer__volunteer_profile', 'volunteer_assignment', 'marked_by'
        ).order_by('-attendance_date')
        events = Event.objects.filter(created_by=request.user).order_by('-start_date')

    event_id = request.GET.get('event')
    if event_id:
        attendances = attendances.filter(event_id=event_id)

    status = request.GET.get('status')
    if status:
        attendances = attendances.filter(status=status)

    return render(request, 'operations/attendance_list.html', {
        'attendances': attendances,
        'events': events,
        'selected_event': event_id,
        'selected_status': status,
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def attendance_correct_view(request, attendance_id):
    """
    Managers and Admins: Manually adjust/correct an attendance record.
    Requires mandatory written correction reason.
    """
    record = get_object_or_404(
        Attendance.objects.select_related('event', 'volunteer', 'volunteer_assignment'),
        pk=attendance_id
    )
    if not can_manage_event(request.user, record.event):
        raise PermissionDenied("You do not have permission to correct attendance for this event.")

    if request.method == 'POST':
        form = AttendanceCorrectionForm(instance=record, data=request.POST)
        if form.is_valid():
            corrected = form.save(commit=False)
            corrected.marked_by = request.user
            try:
                corrected.clean()
                corrected.save()
                messages.success(request, f'Attendance for {record.volunteer.username} corrected successfully.')
                return redirect('operations:event_attendance_list', event_id=record.event.pk)
            except ValidationError as e:
                messages.error(request, str(e.message if hasattr(e, 'message') else e))
        else:
            messages.error(request, 'Please provide all required fields, including correction reason.')
    else:
        form = AttendanceCorrectionForm(instance=record)

    return render(request, 'operations/attendance_correct.html', {
        'record': record,
        'form': form,
    })


# ==============================================================================
# Volunteer Self-Service Views
# ==============================================================================

@volunteer_required
def my_assignments_view(request):
    """
    Volunteer: View assigned events, scheduled shifts, roles, and reporting instructions.
    """
    today = timezone.now().date()
    assignments = VolunteerAssignment.objects.filter(
        volunteer=request.user
    ).select_related('event', 'assigned_by').order_by('-start_date')

    # Get today's attendance records to show punch-in status
    today_attendances = {
        att.volunteer_assignment_id: att
        for att in Attendance.objects.filter(
            volunteer=request.user,
            attendance_date=today
        )
    }

    # Annotate assignments with today's attendance record and permitted window flag
    assignment_items = []
    for a in assignments:
        att = today_attendances.get(a.id)
        # Check if today is within event schedule window
        in_window = False
        if a.event.start_date and a.event.end_date:
            in_window = (a.event.start_date <= today <= a.event.end_date)
        elif a.event.start_date:
            in_window = (a.event.start_date == today)

        assignment_items.append({
            'assignment': a,
            'attendance': att,
            'is_in_window': in_window,
        })

    return render(request, 'operations/my_assignments.html', {
        'assignment_items': assignment_items,
        'today': today,
    })


@login_required
def assignment_detail_view(request, assignment_id):
    """
    Volunteer / Manager: View detailed shift info and reporting instructions.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer', 'assigned_by'),
        pk=assignment_id
    )

    # Permission check: volunteer themselves, or manager/admin
    if assignment.volunteer != request.user and not can_manage_event(request.user, assignment.event):
        raise PermissionDenied("You are not authorized to view this assignment.")

    today = timezone.now().date()
    today_attendance = Attendance.objects.filter(
        volunteer_assignment=assignment,
        attendance_date=today
    ).first()

    in_window = False
    if assignment.event.start_date and assignment.event.end_date:
        in_window = (assignment.event.start_date <= today <= assignment.event.end_date)
    elif assignment.event.start_date:
        in_window = (assignment.event.start_date == today)

    return render(request, 'operations/assignment_detail.html', {
        'assignment': assignment,
        'today_attendance': today_attendance,
        'is_in_window': in_window,
        'today': today,
        'is_manager': can_manage_event(request.user, assignment.event),
    })


@volunteer_required
def punch_in_view(request, assignment_id):
    """
    Volunteer: Punch-in to record attendance for today's assignment.
    Allowed only within the permitted event schedule window.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event'),
        pk=assignment_id,
        volunteer=request.user
    )

    today = timezone.now().date()

    # Enforce permitted event schedule window
    ev = assignment.event
    is_in_window = False
    if ev.start_date and ev.end_date:
        is_in_window = (ev.start_date <= today <= ev.end_date)
    elif ev.start_date:
        is_in_window = (ev.start_date == today)

    if not is_in_window:
        messages.error(
            request,
            f"Punch-in is not permitted today. The event schedule window is "
            f"{ev.start_date} to {ev.end_date or ev.start_date}."
        )
        return redirect('operations:my_assignments')

    # Get or create today's attendance record
    record, created = Attendance.objects.get_or_create(
        volunteer_assignment=assignment,
        attendance_date=today,
        defaults={
            'event': ev,
            'volunteer': request.user,
            'status': 'NOT_MARKED',
        }
    )

    if record.check_in_time:
        messages.info(
            request,
            f"You are already punched in for today at {record.check_in_time.strftime('%I:%M %p')}."
        )
    else:
        record.punch_in()
        messages.success(
            request,
            f"Successfully punched in at {record.check_in_time.strftime('%I:%M %p')}! Status marked as Present."
        )

    return redirect('operations:my_assignments')


@volunteer_required
def punch_out_view(request, assignment_id):
    """
    Volunteer: Punch-out to record departure time for today's assignment.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event'),
        pk=assignment_id,
        volunteer=request.user
    )

    today = timezone.now().date()
    record = Attendance.objects.filter(
        volunteer_assignment=assignment,
        attendance_date=today
    ).first()

    if not record or not record.check_in_time:
        messages.error(request, "You cannot punch out without punching in first.")
        return redirect('operations:my_assignments')

    if record.check_out_time:
        messages.info(
            request,
            f"You have already punched out for today at {record.check_out_time.strftime('%I:%M %p')}."
        )
    else:
        record.punch_out()
        messages.success(
            request,
            f"Successfully punched out at {record.check_out_time.strftime('%I:%M %p')}."
        )

    return redirect('operations:my_assignments')


@volunteer_required
def my_attendance_view(request):
    """
    Volunteer: View own complete attendance history across all assignments.
    """
    attendances = Attendance.objects.filter(
        volunteer=request.user
    ).select_related('event', 'volunteer_assignment', 'marked_by').order_by('-attendance_date')

    return render(request, 'operations/my_attendance.html', {
        'attendances': attendances,
    })


# ==============================================================================
# Volunteer Availability Management
# ==============================================================================

@volunteer_required
def my_availability_view(request):
    """
    Volunteer: View personal availability slots.
    """
    availabilities = VolunteerAvailability.objects.filter(
        volunteer=request.user
    ).select_related('event').order_by('date', 'start_time')

    return render(request, 'operations/my_availability.html', {
        'availabilities': availabilities,
    })


@volunteer_required
def availability_add_view(request):
    """
    Volunteer: Add a new availability time window.
    """
    if request.method == 'POST':
        form = VolunteerAvailabilityForm(request.POST)
        if form.is_valid():
            avail = form.save(commit=False)
            avail.volunteer = request.user
            try:
                avail.clean()
                avail.save()
                messages.success(request, f'Availability on {avail.date} logged successfully.')
                return redirect('operations:my_availability')
            except ValidationError as e:
                messages.error(request, str(e.message if hasattr(e, 'message') else e))
        else:
            messages.error(request, 'Please check your inputs below.')
    else:
        form = VolunteerAvailabilityForm()

    return render(request, 'operations/availability_form.html', {
        'form': form,
        'title': 'Add Availability Slot',
    })


@volunteer_required
def availability_edit_view(request, avail_id):
    """
    Volunteer: Edit an existing availability window.
    """
    avail = get_object_or_404(VolunteerAvailability, pk=avail_id, volunteer=request.user)

    if request.method == 'POST':
        form = VolunteerAvailabilityForm(instance=avail, data=request.POST)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, 'Availability slot updated.')
                return redirect('operations:my_availability')
            except ValidationError as e:
                messages.error(request, str(e.message if hasattr(e, 'message') else e))
        else:
            messages.error(request, 'Please check your inputs below.')
    else:
        form = VolunteerAvailabilityForm(instance=avail)

    return render(request, 'operations/availability_form.html', {
        'form': form,
        'title': 'Edit Availability Slot',
        'is_edit': True,
    })


@volunteer_required
def availability_delete_view(request, avail_id):
    """
    Volunteer: Delete an availability window.
    """
    avail = get_object_or_404(VolunteerAvailability, pk=avail_id, volunteer=request.user)

    if request.method == 'POST':
        date_str = str(avail.date)
        avail.delete()
        messages.success(request, f'Availability for {date_str} removed.')
        return redirect('operations:my_availability')

    return render(request, 'operations/availability_confirm_delete.html', {
        'avail': avail,
    })


# ==============================================================================
# ML Volunteer Recommender & Dataset Integration (Managers & Admins)
# ==============================================================================

@manager_required
def ml_volunteer_recommend_view(request):
    """
    Managers and Admins: Interactive Random Forest ML Volunteer Recommender
    powered by Dataset_Volunteer.csv and live database volunteer profiles.
    """
    model_info = get_model_info()
    all_skills = model_info['skill_columns']

    # Events accessible by current manager/admin for optional context & direct assignment
    if is_admin_user(request.user):
        managed_events = Event.objects.exclude(status='CANCELLED').order_by('-start_date')
    else:
        managed_events = Event.objects.filter(
            Q(created_by=request.user) | Q(created_by__isnull=True)
        ).exclude(status='CANCELLED').order_by('-start_date')

    selected_event = None
    event_id = request.GET.get('event', '').strip()
    if event_id.isdigit():
        selected_event = Event.objects.filter(pk=int(event_id)).first()

    # Parse query inputs (default to Total events=10, Technical + Registration)
    is_submitted = request.GET.get('submitted') == '1'
    try:
        total_events = max(0, int(request.GET.get('total_events', 10)))
    except (TypeError, ValueError):
        total_events = 10

    if 'attend_events' in request.GET:
        try:
            attend_events = max(0, int(request.GET.get('attend_events', 8)))
        except (TypeError, ValueError):
            attend_events = max(0, int(round(total_events * 0.8)))
    else:
        attend_events = max(0, int(round(total_events * 0.8)))

    try:
        top_n = int(request.GET.get('top_n', 5))
        if top_n not in (5, 10, 15, 20):
            top_n = 5
    except (TypeError, ValueError):
        top_n = 5

    if is_submitted:
        selected_skills = [s for s in request.GET.getlist('skills') if s in all_skills]
    elif selected_event:
        selected_skills = [
            s for s in EVENT_CATEGORY_SKILL_HINTS.get(
                selected_event.category,
                ['Technical Skills', 'Registration Management']
            )
            if s in all_skills
        ]
    else:
        selected_skills = [
            s for s in ['Technical Skills', 'Registration Management']
            if s in all_skills
        ]

    rec_result = recommend_volunteers(
        total_events=total_events,
        attend_events=attend_events,
        selected_skills=selected_skills,
        top_n=top_n,
        target_event=selected_event,
    )

    db_volunteer_count = User.objects.filter(
        Q(profile__role='VOLUNTEER') | Q(volunteer_profile__isnull=False)
    ).distinct().count()

    return render(request, 'operations/ml_recommendations.html', {
        'recommendations': rec_result['recommendations'],
        'model_info': rec_result['model_info'],
        'all_skills': all_skills,
        'selected_skills': selected_skills,
        'total_events': total_events,
        'attend_events': attend_events,
        'top_n': top_n,
        'managed_events': managed_events,
        'selected_event': selected_event,
        'db_volunteer_count': db_volunteer_count,
        'dataset_rows_count': len(load_dataset_rows()),
        'is_admin': is_admin_user(request.user),
    })


@manager_required
def ml_model_retrain_view(request):
    """
    Retrains the RandomForestClassifier model from Dataset_Volunteer.csv + live DB VolunteerProfiles.
    """
    if request.method == 'POST':
        info = train_and_save_model(include_db_only=True)
        messages.success(
            request,
            f"Random Forest ML model retrained on {info['sample_count']} volunteer records "
            f"across {info['feature_count']} features (Training Accuracy: {info['training_accuracy_pct']}%)."
        )
    return redirect('operations:ml_recommend')


@manager_required
def import_volunteer_dataset_view(request):
    """
    Syncs all 100 volunteers from Dataset_Volunteer.csv into the EventGrid database
    and retrains the ML model.
    """
    if request.method == 'POST':
        summary = import_volunteers_from_csv()
        info = train_and_save_model(include_db_only=True)
        messages.success(
            request,
            f"Synced {summary['total']} volunteers from Dataset_Volunteer.csv "
            f"({summary['created']} created, {summary['updated']} updated) and updated ML model "
            f"(Accuracy: {info['training_accuracy_pct']}%)."
        )
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER')
    if next_url and ('/operations/' in next_url):
        return redirect(next_url)
    return redirect('operations:ml_recommend')
