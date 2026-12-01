"""
Importer utility for syncing Dataset_Volunteer.csv into EventGrid's database.
Creates or updates User, UserProfile (role='VOLUNTEER'), and VolunteerProfile records.
"""
import csv
from pathlib import Path
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.db import transaction
from accounts.models import UserProfile, VolunteerProfile


DATASET_PATH = Path(settings.BASE_DIR) / 'data' / 'Dataset_Volunteer.csv'
DEFAULT_VOLUNTEER_PASSWORD = 'Volunteer@123'


def load_dataset_rows(csv_path=None):
    """
    Reads Dataset_Volunteer.csv and returns a list of normalized dictionaries.
    """
    path = Path(csv_path) if csv_path else DATASET_PATH
    if not path.exists():
        return []

    rows = []
    with open(path, mode='r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        for raw in reader:
            vol_id = (raw.get('Volunteer id') or '').strip()
            name = (raw.get('volunteer name') or '').strip()
            email = (raw.get('volunteer email') or '').strip().lower()
            phone = (raw.get('phone no.') or '').strip()
            total_events = int(raw.get('Total events') or 0)
            attend_events = int(raw.get('attend events') or 0)
            skills = (raw.get('skills') or '').strip()

            if not vol_id or not name:
                continue

            rows.append({
                'volunteer_id': vol_id,
                'name': name,
                'email': email,
                'phone': phone,
                'total_events': total_events,
                'attend_events': attend_events,
                'skills': skills,
                'skills_list': [s.strip() for s in skills.split(',') if s.strip()],
            })
    return rows


@transaction.atomic
def import_volunteers_from_csv(csv_path=None, default_password=DEFAULT_VOLUNTEER_PASSWORD):
    """
    Imports or updates all volunteers from Dataset_Volunteer.csv into EventGrid's
    User, UserProfile, and VolunteerProfile models.
    Returns summary dict: {'created': int, 'updated': int, 'total': int}.
    """
    rows = load_dataset_rows(csv_path=csv_path)
    created_count = 0
    updated_count = 0
    hashed_default_pw = make_password(default_password)

    for row in rows:
        vol_id = row['volunteer_id']
        full_name = row['name']
        email = row['email']
        phone = row['phone']
        username = vol_id.lower()

        name_parts = full_name.split(' ', 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ''

        # Match existing volunteer by VolunteerProfile.volunteer_id, email, or username
        existing_vp = VolunteerProfile.objects.select_related('user').filter(volunteer_id=vol_id).first()
        if existing_vp:
            user = existing_vp.user
            is_new = False
        else:
            user = User.objects.filter(username=username).first()
            if not user and email:
                user = User.objects.filter(email__iexact=email).first()
            is_new = user is None

        if is_new:
            user = User.objects.create(
                username=username,
                email=email,
                password=hashed_default_pw,
                first_name=first_name,
                last_name=last_name,
            )
            created_count += 1
        else:
            changed = False
            if user.first_name != first_name or user.last_name != last_name or user.email != email:
                user.first_name = first_name
                user.last_name = last_name
                user.email = email
                user.save(update_fields=['first_name', 'last_name', 'email'])
                changed = True
            if changed:
                updated_count += 1

        # Update UserProfile to VOLUNTEER role
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.role = 'VOLUNTEER'
        profile.full_name = full_name
        profile.phone_number = phone
        profile.save()

        # Create or update VolunteerProfile preserving dataset Volunteer ID and stats
        vp = VolunteerProfile.objects.filter(user=user).first()
        if vp is None:
            VolunteerProfile.objects.create(
                user=user,
                volunteer_id=vol_id,
                skills=row['skills'],
                total_events=row['total_events'],
                attended_events=row['attend_events'],
            )
        else:
            vp.skills = row['skills']
            vp.total_events = row['total_events']
            vp.attended_events = row['attend_events']
            vp.save()

    return {
        'created': created_count,
        'updated': updated_count,
        'total': len(rows),
    }
