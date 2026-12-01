"""
Random Forest Volunteer Recommendation Engine for EventGrid.
Implements the scikit-learn RandomForestClassifier pipeline trained on Dataset_Volunteer.csv
(plus live database VolunteerProfiles), persisted via joblib.
"""
import datetime
import warnings
from pathlib import Path
import joblib
import numpy as np
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.preprocessing import LabelEncoder

from .dataset_importer import DATASET_PATH, load_dataset_rows
from .models import VolunteerAssignment


MODEL_DIR = Path(settings.BASE_DIR) / 'operations' / 'saved_models'
MODEL_PATH = MODEL_DIR / 'volunteer_rf_model.joblib'
NUMERIC_COLS = ['Total events', 'attend events']

# Category-to-skills mapping for convenient pre-fill when recommending for an EventGrid event
EVENT_CATEGORY_SKILL_HINTS = {
    'TECHNICAL': ['Technical Skills', 'Registration Management'],
    'CULTURAL': ['Event Management', 'Creative Skills', 'Communication Skills'],
    'SPORTS': ['Event Management', 'Social Work Skills'],
    'WORKSHOP': ['Technical Skills', 'Communication Skills'],
    'SEMINAR': ['Communication Skills', 'Registration Management'],
    'OTHER': ['Event Management', 'Registration Management'],
}


def _to_datetime(d, t):
    if isinstance(d, str):
        d = datetime.date.fromisoformat(d)
    if isinstance(t, str):
        t = datetime.time.fromisoformat(t)
    return datetime.datetime.combine(d, t)


def build_training_records(include_db_only=True):
    """
    Loads training records from Dataset_Volunteer.csv and optionally enriches/appends
    any additional live VolunteerProfile records in the database.
    """
    csv_rows = load_dataset_rows(DATASET_PATH)
    records = list(csv_rows)
    seen_ids = {r['volunteer_id'] for r in records}
    seen_names = {r['name'].lower() for r in records}

    if include_db_only:
        try:
            db_vols = User.objects.filter(
                volunteer_profile__isnull=False
            ).select_related('profile', 'volunteer_profile')
            for u in db_vols:
                vp = u.volunteer_profile
                full_name = (u.profile.full_name if hasattr(u, 'profile') and u.profile.full_name else u.get_full_name()) or u.username
                if vp.volunteer_id in seen_ids or full_name.lower() in seen_names:
                    continue
                skills_list = [s.strip() for s in (vp.skills or '').split(',') if s.strip()]
                if not skills_list:
                    continue
                records.append({
                    'volunteer_id': vp.volunteer_id,
                    'name': full_name,
                    'email': u.email or '',
                    'phone': u.profile.phone_number if hasattr(u, 'profile') else '',
                    'total_events': vp.total_events,
                    'attend_events': vp.attended_events,
                    'skills': vp.skills,
                    'skills_list': skills_list,
                })
        except Exception:
            # Database may not be ready during initial checks/migrations
            pass

    return records


def encode_features(records):
    """
    Builds X_encoded and feature column names matching:
    pd.concat([df[['Total events', 'attend events']], df['skills'].str.get_dummies(sep=', ')], axis=1)
    """
    skill_set = set()
    for row in records:
        skill_set.update(row['skills_list'])
    skill_cols = sorted(skill_set)
    feature_columns = NUMERIC_COLS + skill_cols

    X_rows = []
    y_names = []
    for row in records:
        skill_vector = [1 if s in row['skills_list'] else 0 for s in skill_cols]
        X_rows.append([int(row['total_events']), int(row['attend_events'])] + skill_vector)
        y_names.append(row['name'])

    X_matrix = np.array(X_rows, dtype=float)
    return X_matrix, np.array(y_names), feature_columns, skill_cols


def train_and_save_model(include_db_only=True):
    """
    Trains RandomForestClassifier(n_estimators=100, random_state=42) with LabelEncoder
    and saves the serialized bundle to disk via joblib.
    """
    records = build_training_records(include_db_only=include_db_only)
    if not records:
        raise ValueError("No training records available in Dataset_Volunteer.csv or database.")

    X_matrix, y_names, feature_columns, skill_cols = encode_features(records)

    label_encoder = LabelEncoder()
    y_encoded = label_encoder.fit_transform(y_names)

    rf_model = RandomForestClassifier(n_estimators=100, random_state=42)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        rf_model.fit(X_matrix, y_encoded)

    y_pred = rf_model.predict(X_matrix)
    accuracy = float(accuracy_score(y_encoded, y_pred))

    sample_comparison = []
    for i in range(min(5, len(records))):
        sample_comparison.append({
            'volunteer_id': records[i]['volunteer_id'],
            'actual_name': str(label_encoder.inverse_transform([y_encoded[i]])[0]),
            'predicted_name': str(label_encoder.inverse_transform([y_pred[i]])[0]),
            'match': bool(y_encoded[i] == y_pred[i]),
        })

    volunteer_lookup = {r['name']: r for r in records}

    bundle = {
        'model': rf_model,
        'label_encoder': label_encoder,
        'feature_columns': feature_columns,
        'skill_columns': skill_cols,
        'training_accuracy': accuracy,
        'training_accuracy_pct': round(accuracy * 100.0, 2),
        'sample_count': len(records),
        'feature_count': len(feature_columns),
        'trained_at': timezone.now().isoformat(),
        'volunteer_lookup': volunteer_lookup,
        'sample_comparison': sample_comparison,
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)
    return bundle


def load_or_train_bundle():
    """
    Loads the persisted RandomForest bundle from disk, or trains it automatically if absent.
    """
    if MODEL_PATH.exists():
        try:
            bundle = joblib.load(MODEL_PATH)
            if isinstance(bundle, dict) and 'model' in bundle and 'feature_columns' in bundle:
                return bundle
        except Exception:
            pass
    return train_and_save_model()


def get_model_info():
    """
    Returns metadata & feature summary of the active Random Forest model.
    """
    bundle = load_or_train_bundle()
    return {
        'algorithm': 'RandomForestClassifier (n_estimators=100, random_state=42)',
        'sample_count': bundle['sample_count'],
        'feature_count': bundle['feature_count'],
        'feature_columns': bundle['feature_columns'],
        'skill_columns': bundle['skill_columns'],
        'training_accuracy_pct': bundle['training_accuracy_pct'],
        'trained_at': bundle['trained_at'],
        'model_path': str(MODEL_PATH),
        'sample_comparison': bundle.get('sample_comparison', []),
    }


def _check_event_conflict(db_user, target_event):
    """
    Checks if a database User is already assigned to target_event or has an overlapping shift.
    """
    if not db_user or not target_event:
        return False, False

    already_assigned = VolunteerAssignment.objects.filter(
        event=target_event,
        volunteer=db_user,
        status__in=['ASSIGNED', 'CONFIRMED']
    ).exists()

    if already_assigned:
        return True, True

    ev_start = _to_datetime(target_event.start_date, target_event.start_time)
    ev_end = _to_datetime(target_event.end_date or target_event.start_date, target_event.end_time)

    other_assignments = VolunteerAssignment.objects.filter(
        volunteer=db_user,
        status__in=['ASSIGNED', 'CONFIRMED']
    )
    for a in other_assignments:
        a_start = _to_datetime(a.start_date, a.start_time)
        a_end = _to_datetime(a.end_date or a.start_date, a.end_time)
        if ev_start < a_end and a_start < ev_end:
            return False, True

    return False, False


def recommend_volunteers(total_events=10, attend_events=8, selected_skills=None, top_n=5, target_event=None):
    """
    Runs RandomForestClassifier.predict_proba on the encoded query parameters
    and returns the top_n recommended volunteers enriched with DB User links.
    """
    bundle = load_or_train_bundle()
    rf_model = bundle['model']
    label_encoder = bundle['label_encoder']
    feature_columns = bundle['feature_columns']
    volunteer_lookup = bundle['volunteer_lookup']

    selected_skills = selected_skills or []
    selected_skills_set = set(selected_skills)

    query_row = []
    for col in feature_columns:
        if col == 'Total events':
            query_row.append(float(total_events))
        elif col == 'attend events':
            query_row.append(float(attend_events))
        else:
            query_row.append(1.0 if col in selected_skills_set else 0.0)

    X_query = np.array([query_row], dtype=float)
    probabilities = rf_model.predict_proba(X_query)[0]

    top_n = max(1, min(int(top_n), len(probabilities)))
    sorted_indices = probabilities.argsort()[-top_n:][::-1]
    max_prob = float(probabilities[sorted_indices[0]]) if len(sorted_indices) > 0 and probabilities[sorted_indices[0]] > 0 else 1.0

    # Preload matching DB volunteer users for quick lookup
    db_users_by_vid = {}
    db_users_by_email = {}
    for u in User.objects.filter(volunteer_profile__isnull=False).select_related('profile', 'volunteer_profile'):
        db_users_by_vid[u.volunteer_profile.volunteer_id] = u
        if u.email:
            db_users_by_email[u.email.lower()] = u

    recommendations = []
    for rank_idx, class_idx in enumerate(sorted_indices, start=1):
        vol_name = str(label_encoder.inverse_transform([class_idx])[0])
        prob_pct = round(float(probabilities[class_idx]) * 100.0, 1)
        meta = volunteer_lookup.get(vol_name, {})

        vol_id = meta.get('volunteer_id', f'VOL-{class_idx}')
        email = meta.get('email', '')
        phone = meta.get('phone', '')
        v_total = meta.get('total_events', 0)
        v_attend = meta.get('attend_events', 0)
        att_rate = round((v_attend / v_total) * 100.0, 1) if v_total > 0 else 0.0
        skills_list = meta.get('skills_list', [])
        matched_skills = [s for s in skills_list if s in selected_skills_set]

        db_user = db_users_by_vid.get(vol_id) or (db_users_by_email.get(email.lower()) if email else None)
        already_assigned, has_conflict = _check_event_conflict(db_user, target_event)

        recommendations.append({
            'rank': rank_idx,
            'volunteer_id': vol_id,
            'name': vol_name,
            'email': email,
            'phone': phone,
            'total_events': v_total,
            'attend_events': v_attend,
            'attendance_rate': att_rate,
            'skills': ', '.join(skills_list),
            'skills_list': skills_list,
            'matched_skills': matched_skills,
            'match_pct': prob_pct,
            'bar_width_pct': round((float(probabilities[class_idx]) / max_prob) * 100.0, 1) if max_prob > 0 else 0,
            'db_user': db_user,
            'already_assigned': already_assigned,
            'has_conflict': has_conflict,
        })

    return {
        'recommendations': recommendations,
        'model_info': get_model_info(),
        'query': {
            'total_events': total_events,
            'attend_events': attend_events,
            'selected_skills': selected_skills,
            'top_n': top_n,
        },
    }
