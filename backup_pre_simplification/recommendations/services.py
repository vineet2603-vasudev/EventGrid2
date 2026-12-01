"""
Recommendation services for EventGrid.
Executes candidate discovery, hard business-rule conflict exclusions,
ML Decision Tree inference with transparent rule-based fallback, and candidate ranking.
"""
import datetime
from django.contrib.auth.models import User
from operations.models import VolunteerApplication, VolunteerAssignment
from .ml_engine import extract_candidate_features, load_trained_model
from .models import MLModelMetadata


def to_datetime(d, t):
    if isinstance(d, str):
        d = datetime.date.fromisoformat(d)
    if isinstance(t, str):
        t = datetime.time.fromisoformat(t)
    return datetime.datetime.combine(d, t)


def get_recommended_volunteers(event, required_role, quantity=5):
    """
    Identifies, filters, scores, and ranks suitable volunteer candidates for an event and role.
    Hard business rules (conflict prevention & availability) are never bypassed.
    """
    ev_start_dt = to_datetime(event.start_date, event.start_time)
    ev_end_dt = to_datetime(event.end_date or event.start_date, event.end_time)

    # 1. Retrieve candidates who have applied or are registered for this event or organization
    event_volunteers = User.objects.filter(
        volunteer_applications__event=event,
        volunteer_applications__status='APPROVED'
    ).distinct()

    if not event_volunteers.exists():
        # Fallback to approved volunteers from the same organization
        event_volunteers = User.objects.filter(
            volunteer_applications__event__organization=event.organization,
            volunteer_applications__status='APPROVED'
        ).distinct()

    model = load_trained_model()
    metadata = MLModelMetadata.get_current()
    is_ml_active = model is not None and metadata.is_trained

    candidate_results = []

    for volunteer in event_volunteers:
        # HARD RULE 1: Exclude volunteer if already assigned to this event for this role
        already_assigned_role = VolunteerAssignment.objects.filter(
            event=event,
            volunteer=volunteer,
            assigned_role=required_role,
            status__in=['ASSIGNED', 'CONFIRMED']
        ).exists()
        if already_assigned_role:
            continue

        # HARD RULE 2: Exclude volunteer if they have an overlapping active assignment in ANY event
        active_assignments = VolunteerAssignment.objects.filter(
            volunteer=volunteer,
            status__in=['ASSIGNED', 'CONFIRMED']
        )
        has_overlap = False
        for a in active_assignments:
            a_start_dt = to_datetime(a.start_date, a.start_time)
            a_end_dt = to_datetime(a.end_date or a.start_date, a.end_time)
            # Overlap: start1 < end2 and start2 < end1
            if ev_start_dt < a_end_dt and a_start_dt < ev_end_dt:
                has_overlap = True
                break

        if has_overlap:
            continue

        # Extract normalized feature vector
        features = extract_candidate_features(volunteer, event, required_role)
        skill_match, role_match, exp_score, past_rate, att_rate = features

        # Candidate application details for display
        app = VolunteerApplication.objects.filter(volunteer=volunteer, event=event).first()
        if not app:
            app = VolunteerApplication.objects.filter(volunteer=volunteer).order_by('-applied_at').first()

        skills = app.skills if app else "Not specified"
        experience = app.experience if app else "None recorded"
        preferred_role = app.preferred_role if app else "Any"

        if is_ml_active:
            try:
                # Predict probability of suitability (class 1)
                probs = model.predict_proba([features])[0]
                # If binary classes [0, 1]
                if len(probs) > 1:
                    confidence = probs[1]
                else:
                    confidence = float(model.predict([features])[0])

                score = round(confidence * 100, 1)
                method = 'ML Decision Tree'
                explanation = (
                    f"ML Prediction: {score}% confidence score based on skill match ({int(skill_match*100)}%), "
                    f"role alignment, and past assignment track record."
                )
            except Exception:
                # Safe fallback if feature dimension mismatch
                score, method, explanation = compute_rule_based_score(features, required_role)
        else:
            score, method, explanation = compute_rule_based_score(features, required_role)

        candidate_results.append({
            'volunteer': volunteer,
            'skills': skills,
            'experience': experience,
            'preferred_role': preferred_role,
            'score': score,
            'method': method,
            'explanation': explanation,
            'features': features,
            'is_available': True,
        })

    # Rank candidates descending by score
    candidate_results.sort(key=lambda c: c['score'], reverse=True)

    return {
        'candidates': candidate_results,
        'is_ml_active': is_ml_active,
        'metadata': metadata,
    }


def compute_rule_based_score(features, required_role):
    """
    Transparent rule-based scoring formula:
    40% Skill Match + 30% Preferred Role Match + 15% Past Feedback + 15% Attendance Reliability
    """
    skill_match, role_match, exp_score, past_rate, att_rate = features
    raw_score = (
        (skill_match * 0.40) +
        (role_match * 0.30) +
        (past_rate * 0.15) +
        (att_rate * 0.15)
    )
    score = round(raw_score * 100, 1)
    method = 'Rule-based Fallback'
    explanation = (
        f"Rule-based Match ({score}%): "
        f"Skill similarity ({int(skill_match*100)}%), "
        f"preferred role match ({'Yes' if role_match else 'No'}), "
        f"and attendance consistency ({int(att_rate*100)}%)."
    )
    return score, method, explanation
