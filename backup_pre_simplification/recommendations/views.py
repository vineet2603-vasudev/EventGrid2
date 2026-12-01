"""
Views for the ML-based Volunteer Recommendation System in EventGrid.
"""
import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from events.models import Event
from events.permissions import can_manage_event
from operations.models import VolunteerAssignment
from .models import VolunteerFeedback, MLModelMetadata
from .forms import RecommendationQueryForm, VolunteerFeedbackForm
from .services import get_recommended_volunteers
from .ml_engine import train_decision_tree_model


# ==============================================================================
# Recommendation Dashboard & Query Views
# ==============================================================================

@login_required
def recommendation_dashboard_view(request):
    """
    Overview of managed events with links to generate recommendations and inspect ML model status.
    """
    all_events = Event.objects.select_related('organization').all()
    managed_events = [e for e in all_events if can_manage_event(request.user, e)]

    metadata = MLModelMetadata.get_current()
    feedback_count = VolunteerFeedback.objects.count()

    return render(request, 'recommendations/recommendation_dashboard.html', {
        'managed_events': managed_events,
        'metadata': metadata,
        'feedback_count': feedback_count,
    })


@login_required
def recommendation_query_view(request, event_id):
    """
    Form for an event manager to specify the required role and quantity of volunteers needed.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to generate volunteer recommendations for this event.")

    form = RecommendationQueryForm(request.GET or None)
    if request.GET and form.is_valid():
        role = form.cleaned_data['required_role']
        qty = form.cleaned_data['quantity']
        return redirect(f"{redirect('recommendations:recommendation_results', event_id=event.id).url}?required_role={role}&quantity={qty}")

    return render(request, 'recommendations/recommendation_form.html', {
        'event': event,
        'form': form,
    })


@login_required
def recommendation_results_view(request, event_id):
    """
    Computes, displays, and ranks recommended volunteer candidates.
    Allows the manager to review candidate credentials and select candidates for assignment.
    """
    event = get_object_or_404(Event.objects.select_related('organization'), pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to view recommendations for this event.")

    required_role = request.GET.get('required_role', 'Technical Volunteer')
    try:
        quantity = int(request.GET.get('quantity', 5))
    except (ValueError, TypeError):
        quantity = 5

    rec_data = get_recommended_volunteers(event, required_role, quantity)
    candidates = rec_data['candidates']

    return render(request, 'recommendations/recommendation_results.html', {
        'event': event,
        'required_role': required_role,
        'quantity': quantity,
        'candidates': candidates,
        'is_ml_active': rec_data['is_ml_active'],
        'metadata': rec_data['metadata'],
    })


@login_required
def approve_recommended_volunteers_view(request, event_id):
    """
    Manager action to approve selected candidates and create official VolunteerAssignments.
    Strictly re-verifies availability and assignment conflicts immediately before creation.
    """
    event = get_object_or_404(Event, pk=event_id)
    if not can_manage_event(request.user, event):
        raise PermissionDenied("You do not have permission to assign volunteers for this event.")

    if request.method == 'POST':
        selected_user_ids = request.POST.getlist('selected_volunteers')
        required_role = request.POST.get('required_role', 'Operational Volunteer')

        if not selected_user_ids:
            messages.warning(request, "No candidates were selected for assignment.")
            return redirect('recommendations:recommendation_results', event_id=event.id)

        assigned_count = 0
        skipped_count = 0

        for uid in selected_user_ids:
            try:
                volunteer = User.objects.get(pk=uid)
                # Create assignment via standard model workflow
                assignment = VolunteerAssignment(
                    event=event,
                    volunteer=volunteer,
                    assigned_role=required_role,
                    assigned_by=request.user,
                    start_date=event.start_date,
                    end_date=event.end_date,
                    start_time=event.start_time,
                    end_time=event.end_time,
                    status='CONFIRMED'
                )
                # full_clean() verifies approved application, no conflict, valid dates
                assignment.full_clean()
                assignment.save()
                assigned_count += 1
            except (ValidationError, Exception) as e:
                skipped_count += 1

        if assigned_count > 0:
            messages.success(request, f"Successfully approved and assigned {assigned_count} volunteer(s) for '{required_role}'.")
        if skipped_count > 0:
            messages.warning(request, f"{skipped_count} candidate(s) could not be assigned due to schedule conflicts or validation constraints.")

        return redirect('operations:event_applications_list', event_id=event.id)

    return redirect('recommendations:recommendation_dashboard')


# ==============================================================================
# Manager Volunteer Feedback Workflow
# ==============================================================================

@login_required
def volunteer_feedback_view(request, assignment_id):
    """
    Form for Event Managers to submit or update performance feedback for a completed duty.
    Labels are saved as ground-truth for subsequent DecisionTree training.
    """
    assignment = get_object_or_404(
        VolunteerAssignment.objects.select_related('event', 'volunteer'),
        pk=assignment_id
    )

    if not can_manage_event(request.user, assignment.event) and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to submit feedback for this assignment.")

    # Get existing feedback or initialize new
    feedback_instance = VolunteerFeedback.objects.filter(volunteer_assignment=assignment).first()

    if request.method == 'POST':
        form = VolunteerFeedbackForm(data=request.POST, instance=feedback_instance)
        if form.is_valid():
            fb = form.save(commit=False)
            fb.volunteer_assignment = assignment
            fb.reviewed_by = request.user
            fb.save()
            messages.success(request, f"Feedback for {assignment.volunteer.username} recorded successfully.")
            return redirect('operations:volunteer_history')
    else:
        form = VolunteerFeedbackForm(instance=feedback_instance)

    return render(request, 'recommendations/volunteer_feedback_form.html', {
        'form': form,
        'assignment': assignment,
        'event': assignment.event,
    })


# ==============================================================================
# Model Management & Audit Views
# ==============================================================================

@login_required
def model_status_view(request):
    """
    Audits the current status of the ML model, sample size, evaluation metrics, and fallback status.
    """
    metadata = MLModelMetadata.get_current()
    feedback_records = VolunteerFeedback.objects.select_related(
        'volunteer_assignment__event', 'volunteer_assignment__volunteer', 'reviewed_by'
    ).all()

    can_train = request.user.is_staff or request.user.is_superuser

    return render(request, 'recommendations/model_status.html', {
        'metadata': metadata,
        'feedback_records': feedback_records,
        'can_train': can_train,
    })


@login_required
def train_model_view(request):
    """
    Admin action to train or retrain the DecisionTreeClassifier model.
    Checks data sufficiency and prevents unauthorized training.
    """
    if not (request.user.is_staff or request.user.is_superuser):
        raise PermissionDenied("Only authorized staff administrators can trigger ML model training.")

    if request.method == 'POST':
        success, message = train_decision_tree_model()
        if success:
            messages.success(request, f"ML Model Training Complete: {message}")
        else:
            messages.warning(request, f"Model Training Notice: {message}")

    return redirect('recommendations:model_status')
