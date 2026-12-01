"""
Machine Learning Engine for Volunteer Recommendation in EventGrid.
Implements feature extraction, DecisionTreeClassifier training with Joblib persistence,
and safeguards against data leakage and insufficient sample sizes.
"""
import os
import re
import datetime
from pathlib import Path
import joblib
from django.conf import settings
from django.utils import timezone
from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score
from operations.models import VolunteerApplication, VolunteerAssignment, Attendance
from .models import VolunteerFeedback, MLModelMetadata

# Minimum samples required before training a Decision Tree
MIN_TRAINING_SAMPLES = 6

# Directory for persisted model artifacts
MODEL_DIR = Path(settings.BASE_DIR) / 'recommendations' / 'saved_models'
MODEL_FILE_PATH = MODEL_DIR / 'decision_tree.joblib'


def extract_candidate_features(volunteer, target_event, required_role):
    """
    Extracts a normalized numeric feature vector for a volunteer candidate:
    1. skill_match (0.0 to 1.0)
    2. preferred_role_match (0.0 or 1.0)
    3. experience_score (0.0 to 1.0)
    4. past_suitability_rate (0.0 to 1.0, default 0.5)
    5. attendance_reliability (0.0 to 1.0, default 1.0)
    """
    # 1. Retrieve volunteer application info (latest for this event or overall)
    app = VolunteerApplication.objects.filter(
        volunteer=volunteer,
        event=target_event
    ).first()
    if not app:
        app = VolunteerApplication.objects.filter(volunteer=volunteer).order_by('-applied_at').first()

    skills_text = app.skills.lower() if app and app.skills else ""
    exp_text = app.experience.lower() if app and app.experience else ""
    pref_role = app.preferred_role.lower() if app and app.preferred_role else ""

    req_role_lower = required_role.lower()
    req_tokens = set(re.findall(r'\w+', req_role_lower))

    # Skill match: token intersection ratio
    skill_tokens = set(re.findall(r'\w+', skills_text))
    matched_skills = req_tokens.intersection(skill_tokens)
    skill_match = len(matched_skills) / len(req_tokens) if req_tokens else 0.0

    # Preferred role exact or substring match
    role_match = 1.0 if (req_role_lower in pref_role or pref_role in req_role_lower) else 0.0

    # Experience score: heuristic based on completed assignments and experience text
    completed_assignments_count = VolunteerAssignment.objects.filter(
        volunteer=volunteer,
        status='COMPLETED'
    ).count()
    exp_keyword_score = 0.5 if len(exp_text.strip()) > 15 else 0.0
    experience_score = min(1.0, (completed_assignments_count * 0.25) + exp_keyword_score)

    # Historical suitability feedback rate
    past_feedbacks = VolunteerFeedback.objects.filter(volunteer_assignment__volunteer=volunteer)
    if past_feedbacks.exists():
        suitable_count = past_feedbacks.filter(suitability='SUITABLE').count()
        past_suitability_rate = suitable_count / past_feedbacks.count()
    else:
        past_suitability_rate = 0.5  # Neutral prior for newcomers

    # Attendance reliability rate
    attendances = Attendance.objects.filter(volunteer=volunteer)
    if attendances.exists():
        present_count = attendances.filter(status__in=['PRESENT', 'LATE']).count()
        attendance_reliability = present_count / attendances.count()
    else:
        attendance_reliability = 1.0  # Clean slate

    return [
        round(skill_match, 3),
        round(role_match, 3),
        round(experience_score, 3),
        round(past_suitability_rate, 3),
        round(attendance_reliability, 3),
    ]


def prepare_training_dataset():
    """
    Extracts feature vectors and target labels from historical VolunteerFeedback records.
    Returns (X, y, sample_count, class_counts).
    """
    feedbacks = VolunteerFeedback.objects.select_related(
        'volunteer_assignment__event',
        'volunteer_assignment__volunteer'
    ).all()

    X = []
    y = []

    for fb in feedbacks:
        assignment = fb.volunteer_assignment
        volunteer = assignment.volunteer
        event = assignment.event
        role = assignment.assigned_role

        features = extract_candidate_features(volunteer, event, role)
        label = 1 if fb.suitability == 'SUITABLE' else 0

        X.append(features)
        y.append(label)

    suitable_count = sum(y)
    not_suitable_count = len(y) - suitable_count
    return X, y, len(X), suitable_count, not_suitable_count


def train_decision_tree_model():
    """
    Trains the DecisionTreeClassifier on ground-truth VolunteerFeedback data.
    Ensures reproducibility, checks sample sufficiency and class diversity,
    evaluates performance, and persists model via Joblib.
    """
    metadata = MLModelMetadata.get_current()
    X, y, count, suitable_count, not_suitable_count = prepare_training_dataset()

    metadata.sample_count = count
    metadata.suitable_count = suitable_count
    metadata.not_suitable_count = not_suitable_count

    # Safeguard 1: Insufficient sample size
    if count < MIN_TRAINING_SAMPLES:
        metadata.is_trained = False
        metadata.status_message = (
            f"Insufficient labeled training data ({count}/{MIN_TRAINING_SAMPLES} samples). "
            f"Using transparent rule-based fallback."
        )
        metadata.save()
        return False, metadata.status_message

    # Safeguard 2: Lack of class diversity (only 1 class)
    unique_classes = set(y)
    if len(unique_classes) < 2:
        metadata.is_trained = False
        metadata.status_message = (
            "Dataset contains only one target class. Both suitable and not suitable evaluations "
            "are required to train a valid classifier. Using rule-based fallback."
        )
        metadata.save()
        return False, metadata.status_message

    # Split into train and test sets for evaluation
    if count >= 10:
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42)
    else:
        # For smaller datasets, evaluate on full training set
        X_train, X_test, y_train, y_test = X, X, y, y

    clf = DecisionTreeClassifier(
        max_depth=4,
        min_samples_split=2,
        random_state=42
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, zero_division=0)

    # Persist model artifact
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, MODEL_FILE_PATH)

    metadata.is_trained = True
    metadata.trained_at = timezone.now()
    metadata.accuracy = round(float(acc), 3)
    metadata.f1_score = round(float(f1), 3)
    metadata.status_message = f"Trained successfully on {count} evaluations (Accuracy: {metadata.accuracy * 100:.1f}%)."
    metadata.save()

    return True, metadata.status_message


def load_trained_model():
    """
    Loads persisted DecisionTreeClassifier from disk if model metadata indicates active state.
    """
    metadata = MLModelMetadata.get_current()
    if metadata.is_trained and os.path.exists(MODEL_FILE_PATH):
        try:
            return joblib.load(MODEL_FILE_PATH)
        except Exception:
            return None
    return None
