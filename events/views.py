"""
Views for the Event Management Module in EventGrid.
Handles event browsing, creation, editing, publishing, student registrations,
and event updates/announcements across the 4 roles.
"""
import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .models import Event, EventRegistration, EventUpdate
from .forms import EventForm, EventRegistrationForm, EventUpdateForm
from operations.models import VolunteerAssignment
from accounts.permissions import (
    can_manage_event,
    is_admin_user,
    is_manager_user,
    is_student_user,
    manager_required,
)


def landing_page_view(request):
    """
    Public landing page for EventGrid.
    Serves as the front door for event discovery, featured showcases,
    upcoming events grid, monthly interactive calendar, and memories gallery.
    """
    today = timezone.now().date()

    # 1. Published events
    published_events = Event.objects.filter(status='PUBLISHED').order_by('start_date', 'start_time')

    # 2. Featured events: top 3 published upcoming events (or top published events)
    featured_events = published_events.filter(start_date__gte=today)[:3]
    if not featured_events.exists():
        featured_events = published_events[:3]

    # 3. Upcoming events (start date >= today)
    upcoming_events = published_events.filter(start_date__gte=today)

    # 4. Completed events (for memory gallery)
    completed_events = Event.objects.filter(status='COMPLETED').order_by('-end_date')[:6]

    # 5. Interactive Calendar Data (JSON serialized for vanilla JS monthly calendar)
    all_visible_events = Event.objects.filter(status__in=['PUBLISHED', 'COMPLETED']).order_by('start_date')
    calendar_events = []
    for ev in all_visible_events:
        calendar_events.append({
            'id': ev.id,
            'title': ev.title,
            'category': ev.get_category_display(),
            'category_code': ev.category,
            'venue': ev.venue,
            'start_date': ev.start_date.isoformat(),
            'end_date': ev.end_date.isoformat(),
            'start_time': ev.start_time.strftime('%I:%M %p') if ev.start_time else '',
            'end_time': ev.end_time.strftime('%I:%M %p') if ev.end_time else '',
            'status': ev.get_status_display(),
            'status_code': ev.status,
            'url': reverse('events:event_detail', kwargs={'pk': ev.id}),
            'description': (ev.description[:110] + '...') if len(ev.description) > 110 else ev.description,
            'image_url': ev.cover_image_url,
        })

    # High-level statistics
    total_events_count = Event.objects.filter(status__in=['PUBLISHED', 'COMPLETED']).count()
    total_participants_count = EventRegistration.objects.filter(status='REGISTERED').count()
    active_categories_count = Event.objects.filter(status__in=['PUBLISHED', 'COMPLETED']).values('category').distinct().count()

    context = {
        'is_landing_page': True,
        'featured_events': featured_events,
        'upcoming_events': upcoming_events,
        'completed_events': completed_events,
        'calendar_events_json': json.dumps(calendar_events),
        'categories': Event.CATEGORY_CHOICES,
        'total_events_count': total_events_count,
        'total_participants_count': total_participants_count,
        'active_categories_count': active_categories_count,
        'today': today,
    }
    return render(request, 'landing.html', context)


def event_list_view(request):
    """
    Public and participant discovery page for upcoming events.
    Visitors can browse without logging in.
    """
    events = Event.objects.all().order_by('start_date', 'start_time')

    # Search filter
    q = request.GET.get('q', '').strip()
    if q:
        events = events.filter(
            Q(title__icontains=q) |
            Q(description__icontains=q) |
            Q(venue__icontains=q)
        )

    # Category filter
    category = request.GET.get('category', '').strip()
    if category:
        events = events.filter(category=category)

    # Date filter
    date_filter = request.GET.get('date', '').strip()
    if date_filter:
        events = events.filter(start_date=date_filter)

    # For ordinary visitors and students, only show Published and Completed events
    can_manage_events = is_manager_user(request.user)
    if not can_manage_events:
        events = events.filter(status__in=['PUBLISHED', 'COMPLETED'])

    categories = Event.CATEGORY_CHOICES

    return render(request, 'events/event_list.html', {
        'events': events,
        'categories': categories,
        'search_query': q,
        'selected_category': category,
        'selected_date': date_filter,
        'can_manage_events': can_manage_events,
    })


def event_detail_view(request, pk):
    """
    Detailed view of an individual event.
    Displays venue, dates, times, capacity, registration status, and event updates.
    """
    event = get_object_or_404(Event.objects.select_related('created_by'), pk=pk)

    can_manage = can_manage_event(request.user, event)

    # Visibility checks: Draft events are only viewable by event managers / admins
    if event.status == 'DRAFT' and not can_manage:
        raise PermissionDenied("You do not have permission to view this draft event.")

    # Check student registration status
    user_registration = None
    if request.user.is_authenticated:
        user_registration = EventRegistration.objects.filter(
            event=event,
            participant=request.user,
            status='REGISTERED'
        ).first()

    # Event announcements and updates
    updates = event.updates.select_related('author').order_by('-created_at')

    return render(request, 'events/event_detail.html', {
        'event': event,
        'can_manage': can_manage,
        'user_registration': user_registration,
        'updates': updates,
    })


@manager_required
def event_create_view(request):
    """
    Create a new event. Restricted to Managers and Admins.
    """
    if request.method == 'POST':
        form = EventForm(data=request.POST, files=request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.created_by = request.user
            event.save()
            messages.success(request, f'Event "{event.title}" was successfully created!')
            return redirect('events:event_detail', pk=event.pk)
        else:
            messages.error(request, 'Please correct the errors in the event form below.')
    else:
        form = EventForm()

    return render(request, 'events/event_form.html', {
        'form': form,
        'title': 'Create New Event',
        'is_edit': False,
    })


@login_required
def event_edit_view(request, pk):
    """
    Edit existing event details. Restricted to the event's Manager or Admin.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to edit this event.")

    if request.method == 'POST':
        form = EventForm(instance=event, data=request.POST, files=request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, f'Event "{event.title}" details updated successfully.')
            return redirect('events:event_detail', pk=event.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = EventForm(instance=event)

    return render(request, 'events/event_form.html', {
        'form': form,
        'event': event,
        'title': f'Edit {event.title}',
        'is_edit': True,
    })


@login_required
def event_publish_view(request, pk):
    """
    Publish a draft event so it becomes visible to students.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to publish this event.")

    event.status = 'PUBLISHED'
    event.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'Event "{event.title}" is now Published!')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_cancel_view(request, pk):
    """
    Cancel an active event.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to cancel this event.")

    event.status = 'CANCELLED'
    event.save(update_fields=['status', 'updated_at'])
    messages.warning(request, f'Event "{event.title}" has been marked as Cancelled.')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_delete_view(request, pk):
    """
    Delete an event. Restricted to Admin or the creating Manager.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to delete this event.")

    if request.method == 'POST':
        title = event.title
        event.delete()
        messages.success(request, f'Event "{title}" was deleted.')
        return redirect('events:my_events')

    return render(request, 'events/event_confirm_delete.html', {
        'event': event,
    })


@manager_required
def my_events_view(request):
    """
    Manager / Admin view of managed events.
    Admins see all events; Managers see events created by them.
    """
    if is_admin_user(request.user):
        events = Event.objects.all().order_by('-start_date')
    else:
        events = Event.objects.filter(created_by=request.user).order_by('-start_date')

    return render(request, 'events/my_events.html', {
        'events': events,
        'is_admin': is_admin_user(request.user),
    })


# ==============================================================================
# Student Registration Views
# ==============================================================================

@login_required
def event_register_view(request, pk):
    """
    Student registers for an event.
    Enforces capacity limits, deadlines, and single registration rule.
    """
    event = get_object_or_404(Event, pk=pk)

    # Check if student is already registered
    existing_reg = EventRegistration.objects.filter(
        event=event,
        participant=request.user
    ).first()

    if existing_reg and existing_reg.status == 'REGISTERED':
        messages.info(request, 'You are already registered for this event.')
        return redirect('events:event_detail', pk=event.pk)

    if not event.is_registration_open:
        messages.error(request, 'Registration for this event is currently closed.')
        return redirect('events:event_detail', pk=event.pk)

    if request.method == 'POST':
        form = EventRegistrationForm(request.POST)
        if form.is_valid():
            if existing_reg:
                existing_reg.status = 'REGISTERED'
                existing_reg.notes = form.cleaned_data.get('notes', '')
                existing_reg.save()
            else:
                EventRegistration.objects.create(
                    event=event,
                    participant=request.user,
                    status='REGISTERED',
                    notes=form.cleaned_data.get('notes', '')
                )
            messages.success(request, f'Successfully registered for "{event.title}"!')
            return redirect('events:my_registrations')
    else:
        form = EventRegistrationForm()

    return render(request, 'events/event_register.html', {
        'event': event,
        'form': form,
    })


@login_required
def my_registrations_view(request):
    """
    Student view of their active and upcoming event registrations.
    """
    today = timezone.now().date()
    registrations = EventRegistration.objects.filter(
        participant=request.user,
        status='REGISTERED',
        event__end_date__gte=today
    ).select_related('event').order_by('event__start_date')

    return render(request, 'events/my_registrations.html', {
        'registrations': registrations,
    })


@login_required
def my_history_view(request):
    """
    Student view of their previous event registration and participation history.
    """
    today = timezone.now().date()
    past_registrations = EventRegistration.objects.filter(
        participant=request.user,
        event__end_date__lt=today,
        status='REGISTERED'
    ).select_related('event').order_by('-event__end_date')

    return render(request, 'events/my_history.html', {
        'registrations': past_registrations,
    })


@manager_required
def event_registrations_list_view(request, pk):
    """
    Manager / Admin view of all registered students for a specific event.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to view registrations for this event.")

    registrations = event.registrations.select_related('participant', 'participant__profile').all().order_by('-registered_at')

    return render(request, 'events/event_registrations.html', {
        'event': event,
        'registrations': registrations,
    })


@manager_required
def all_registrations_view(request):
    """
    Admin & Manager: View all student registrations across permitted events.
    """
    if is_admin_user(request.user):
        registrations = EventRegistration.objects.select_related('event', 'participant', 'participant__profile').all().order_by('-registered_at')
    else:
        registrations = EventRegistration.objects.filter(
            event__created_by=request.user
        ).select_related('event', 'participant', 'participant__profile').all().order_by('-registered_at')

    return render(request, 'events/all_registrations.html', {
        'registrations': registrations,
        'is_admin': is_admin_user(request.user),
    })


# ==============================================================================
# Event Updates and Announcements
# ==============================================================================

@manager_required
def event_update_create_view(request, pk=None):
    """
    Manager / Admin publishes an announcement / update.
    Can be tied to a specific event (if pk provided) or general/selectable.
    """
    event = None
    if pk:
        event = get_object_or_404(Event, pk=pk)
        if not can_manage_event(request.user, event):
            raise PermissionDenied("You are not authorized to post updates for this event.")

    if request.method == 'POST':
        form = EventUpdateForm(request.POST, user=request.user, fixed_event=event)
        if form.is_valid():
            upd = form.save(commit=False)
            if event:
                upd.event = event
            if upd.event and not can_manage_event(request.user, upd.event):
                form.add_error('event', 'You are not authorized to post updates for this event.')
            else:
                upd.author = request.user
                upd.save()
                target_desc = f'for "{upd.event.title}"' if upd.event else 'across the platform'
                messages.success(request, f'Announcement "{upd.title}" successfully published {target_desc}!')
                if upd.event:
                    return redirect('events:event_detail', pk=upd.event.pk)
                return redirect('events:event_updates_list')
        else:
            messages.error(request, 'Please correct the errors in the announcement form below.')
    else:
        form = EventUpdateForm(user=request.user, fixed_event=event)

    return render(request, 'events/event_update_form.html', {
        'event': event,
        'form': form,
        'title': f'Post Announcement &bull; {event.title}' if event else 'Post New Announcement',
        'is_edit': False,
    })


@manager_required
def event_update_edit_view(request, update_id):
    """
    Manager / Admin: Edit an existing announcement.
    """
    upd = get_object_or_404(EventUpdate, pk=update_id)
    if upd.author != request.user and not is_admin_user(request.user):
        raise PermissionDenied("You are not authorized to edit this announcement.")

    if request.method == 'POST':
        form = EventUpdateForm(request.POST, instance=upd, user=request.user, fixed_event=upd.event)
        if form.is_valid():
            form.save()
            messages.success(request, f'Announcement "{upd.title}" updated successfully.')
            return redirect('events:event_updates_list')
    else:
        form = EventUpdateForm(instance=upd, user=request.user, fixed_event=upd.event)

    return render(request, 'events/event_update_form.html', {
        'event': upd.event,
        'form': form,
        'title': 'Edit Announcement',
        'is_edit': True,
    })


@manager_required
def event_update_delete_view(request, update_id):
    """
    Manager / Admin: Delete an existing announcement.
    """
    upd = get_object_or_404(EventUpdate, pk=update_id)
    if upd.author != request.user and not is_admin_user(request.user):
        raise PermissionDenied("You are not authorized to delete this announcement.")

    if request.method == 'POST':
        title = upd.title
        upd.delete()
        messages.success(request, f'Announcement "{title}" was successfully deleted.')
        return redirect('events:event_updates_list')

    return redirect('events:event_updates_list')


def event_updates_list_view(request):
    """
    View list of event updates and announcements.
    Open to visitors and authenticated users; Managers and Admins can create and manage them.
    """
    is_mgr = is_manager_user(request.user) if request.user.is_authenticated else False
    is_adm = is_admin_user(request.user) if request.user.is_authenticated else False

    if is_adm or is_mgr:
        updates = EventUpdate.objects.select_related('event', 'author').all().order_by('-created_at')
    else:
        # Show general announcements + announcements for all published events
        updates = EventUpdate.objects.filter(
            Q(event__isnull=True) | Q(event__status='PUBLISHED')
        ).select_related('event', 'author').order_by('-created_at')

    return render(request, 'events/event_updates_list.html', {
        'updates': updates,
        'is_manager': is_mgr or is_adm,
        'can_post': is_mgr or is_adm,
    })
