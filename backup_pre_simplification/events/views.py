"""
Views for the Event Management Module in EventGrid.
Handles event lifecycle, parent/sub-event relationships, filtering, and participant registration.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from organizations.models import Organization, Membership
from .models import Event, EventRegistration
from .forms import EventForm, EventRegistrationForm
from .permissions import can_manage_event, can_create_event_in_org, can_view_event


def event_list_view(request):
    """
    Public and participant discovery page for upcoming events.
    Filters events according to visibility, categories, search queries, and dates.
    """
    events = Event.objects.select_related('organization', 'organizer_club', 'department', 'parent_event').all()

    # Search filter
    q = request.GET.get('q', '').strip()
    if q:
        events = events.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(venue__icontains=q))

    # Category filter
    category = request.GET.get('category', '').strip()
    if category:
        events = events.filter(category=category)

    # Status filter (default to Published for public view unless manager explicitly filters)
    status = request.GET.get('status', '').strip()
    if status:
        events = events.filter(status=status)
    else:
        events = events.filter(status__in=['PUBLISHED', 'COMPLETED'])

    # Date filter
    date_filter = request.GET.get('date', '').strip()
    if date_filter:
        events = events.filter(start_date=date_filter)

    # Filter by user view permissions
    visible_events = [e for e in events if can_view_event(request.user, e)]

    # Collect categories for the filter dropdown
    categories = Event.CATEGORY_CHOICES

    return render(request, 'events/event_list.html', {
        'events': visible_events,
        'categories': categories,
        'search_query': q,
        'selected_category': category,
        'selected_status': status,
        'selected_date': date_filter,
    })


def event_detail_view(request, pk):
    """
    Detailed view of an individual event or festival.
    Displays sub-events for parent festivals and parent information for sub-events.
    """
    event = get_object_or_404(
        Event.objects.select_related('organization', 'organizer_club', 'department', 'parent_event', 'created_by'),
        pk=pk
    )

    if not can_view_event(request.user, event):
        raise PermissionDenied("You do not have permission to view this event.")

    can_manage = can_manage_event(request.user, event)
    sub_events = event.sub_events.select_related('organizer_club', 'department').all()

    # User registration status check
    user_registration = None
    if request.user.is_authenticated:
        user_registration = EventRegistration.objects.filter(
            event=event,
            participant=request.user,
            status='REGISTERED'
        ).first()

    return render(request, 'events/event_detail.html', {
        'event': event,
        'can_manage': can_manage,
        'sub_events': sub_events,
        'user_registration': user_registration,
    })


@login_required
def event_create_view(request):
    """
    Create a new event or sub-event.
    Restricted to Organization Admins and authorized Managers.
    """
    org_id = request.GET.get('org_id')
    parent_id = request.GET.get('parent_id')

    preselected_org = None
    preselected_parent = None

    if org_id:
        preselected_org = get_object_or_404(Organization, pk=org_id)
    if parent_id:
        preselected_parent = get_object_or_404(Event, pk=parent_id)
        if not preselected_org:
            preselected_org = preselected_parent.organization

    # Permission verification
    if preselected_org and not can_create_event_in_org(request.user, preselected_org):
        raise PermissionDenied("You are not authorized to create events in this organization.")

    # General check: user must have Admin/Manager role in at least one organization
    if not request.user.is_superuser:
        has_manage_access = Membership.objects.filter(
            user=request.user,
            role__in=['ADMIN', 'MANAGER'],
            is_active=True
        ).exists()
        if not has_manage_access:
            raise PermissionDenied("Only Organization Admins and Managers can create events.")

    if request.method == 'POST':
        form = EventForm(
            user=request.user,
            organization=preselected_org,
            parent_event=preselected_parent,
            data=request.POST
        )
        if form.is_valid():
            event = form.save(commit=False)
            event.created_by = request.user
            event.save()
            messages.success(request, f'Event "{event.title}" was successfully created!')
            return redirect('events:event_detail', pk=event.pk)
        else:
            messages.error(request, 'Please correct the errors in the event schedule or details below.')
    else:
        form = EventForm(
            user=request.user,
            organization=preselected_org,
            parent_event=preselected_parent
        )

    return render(request, 'events/event_form.html', {
        'form': form,
        'title': 'Create New Event',
        'is_edit': False,
        'parent_event': preselected_parent,
    })


@login_required
def event_edit_view(request, pk):
    """
    Edit existing event details.
    Restricted to Organization Admins and authorized Managers of the event.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to edit this event.")

    if request.method == 'POST':
        form = EventForm(user=request.user, instance=event, data=request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f'Event "{event.title}" details updated successfully.')
            return redirect('events:event_detail', pk=event.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = EventForm(user=request.user, instance=event)

    return render(request, 'events/event_form.html', {
        'form': form,
        'event': event,
        'title': f'Edit {event.title}',
        'is_edit': True,
    })


@login_required
def event_publish_view(request, pk):
    """
    Publish a draft event so it becomes visible to participants.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to publish this event.")

    event.status = 'PUBLISHED'
    event.save()
    messages.success(request, f'Event "{event.title}" is now Published and open to participants!')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_cancel_view(request, pk):
    """
    Cancel an event.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to cancel this event.")

    event.status = 'CANCELLED'
    event.save()
    messages.warning(request, f'Event "{event.title}" has been Cancelled.')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_complete_view(request, pk):
    """
    Mark an event as Completed after it concludes.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You are not authorized to mark this event as completed.")

    event.status = 'COMPLETED'
    event.save()
    messages.info(request, f'Event "{event.title}" has been marked as Completed.')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_register_view(request, pk):
    """
    Handle participant registration for an event.
    """
    event = get_object_or_404(Event, pk=pk)

    if not can_view_event(request.user, event):
        raise PermissionDenied("You are not permitted to register for this event.")

    # Check existing active registration
    existing = EventRegistration.objects.filter(event=event, participant=request.user).first()
    if existing and existing.status == 'REGISTERED':
        messages.info(request, 'You are already registered for this event.')
        return redirect('events:event_detail', pk=event.pk)

    # Check if registration is open
    if not event.is_registration_open:
        messages.error(request, 'Registration for this event is currently closed or capacity is full.')
        return redirect('events:event_detail', pk=event.pk)

    # Existing or newly initialized instance
    instance = existing if existing else EventRegistration(event=event, participant=request.user)

    if request.method == 'POST':
        form = EventRegistrationForm(request.POST, instance=instance)
        if form.is_valid():
            reg = form.save(commit=False)
            reg.event = event
            reg.participant = request.user
            reg.status = 'REGISTERED'
            try:
                reg.save()
                messages.success(request, f'Successfully registered for "{event.title}"!')
                return redirect('events:my_registrations')
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the registration details.')
    else:
        form = EventRegistrationForm(instance=instance)

    return render(request, 'events/event_registration.html', {
        'form': form,
        'event': event,
    })


@login_required
def my_registrations_view(request):
    """
    Display events the logged-in user has registered for.
    """
    registrations = EventRegistration.objects.filter(
        participant=request.user
    ).select_related('event__organization', 'event__organizer_club')

    return render(request, 'events/my_registrations.html', {
        'registrations': registrations,
    })


@login_required
def registration_cancel_view(request, reg_pk):
    """
    Allow a participant to cancel their own registration.
    """
    registration = get_object_or_404(EventRegistration, pk=reg_pk, participant=request.user)
    registration.status = 'CANCELLED'
    registration.save()
    messages.info(request, f'Your registration for "{registration.event.title}" has been cancelled.')
    return redirect('events:my_registrations')


@login_required
def managed_events_view(request):
    """
    Overview of events the logged-in user has authority to manage across their organizations.
    """
    all_events = Event.objects.select_related('organization', 'organizer_club', 'department').all()
    managed_events = [e for e in all_events if can_manage_event(request.user, e)]

    return render(request, 'events/managed_events.html', {
        'managed_events': managed_events,
    })


@login_required
def event_registrations_list_view(request, pk):
    """
    Display list of registered participants for organizers.
    Restricted to event managers.
    """
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to view participant lists for this event.")

    registrations = event.registrations.select_related('participant__profile').all()

    return render(request, 'events/event_registrations_list.html', {
        'event': event,
        'registrations': registrations,
    })
