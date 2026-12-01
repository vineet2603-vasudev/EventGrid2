import os
import sys
import csv
import io

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from events.models import Event
from operations.models import Team, Task, VolunteerApplication, VolunteerAssignment, Attendance
from notifications.models import Incident, ManpowerRequest

def test_full_business_workflows():
    print("=" * 80)
    print("TESTING FULL BUSINESS LOGIC & WORKFLOWS")
    print("=" * 80)

    admin = User.objects.get(username='admin')
    manager = User.objects.get(username='manager1')
    volunteer = User.objects.get(username='alex_volunteer')
    attendee = User.objects.get(username='student_sam')
    event = Event.objects.first()

    errors = []

    # 1. Test CSV Exports
    print("\n[1] Testing CSV Exports...")
    export_urls = [
        "/reports/events/export/",
        "/reports/volunteers/export/",
        "/reports/attendance/export/",
        "/reports/teams-tasks/export/",
        "/reports/incidents/export/",
        "/reports/my-summary/export/",
    ]
    client_admin = Client()
    client_admin.force_login(admin)

    for url in export_urls:
        try:
            resp = client_admin.get(url)
            if resp.status_code != 200:
                errors.append(f"Export {url} returned status {resp.status_code}")
                print(f"  FAILED {url}: status {resp.status_code}")
                continue
            if 'text/csv' not in resp.get('Content-Type', ''):
                errors.append(f"Export {url} invalid Content-Type: {resp.get('Content-Type')}")
                print(f"  FAILED {url}: not CSV Content-Type")
                continue
            # Parse CSV content to verify valid formatting
            content = resp.content.decode('utf-8')
            reader = csv.reader(io.StringIO(content))
            rows = list(reader)
            if len(rows) < 1:
                errors.append(f"Export {url} returned empty CSV")
                print(f"  FAILED {url}: empty CSV")
            else:
                print(f"  SUCCESS {url}: {len(rows)} rows parsed cleanly (Headers: {rows[0][:3]}...)")
        except Exception as e:
            errors.append(f"Export {url} exception: {e}")
            print(f"  EXCEPTION {url}: {e}")

    # 2. Test Recommendation Flow
    print("\n[2] Testing Recommendation ML Flow...")
    client_mgr = Client()
    client_mgr.force_login(manager)

    try:
        # Query recommendations with role & quantity
        rec_post_url = f"/recommendations/event/{event.id}/?required_role=Technical%20Volunteer&quantity=3"
        resp = client_mgr.get(rec_post_url)
        if resp.status_code not in [200, 302]:
            errors.append(f"Recommendation query failed with status {resp.status_code}")
            print(f"  FAILED Recommendation query: {resp.status_code}")
        else:
            print(f"  SUCCESS Recommendation query returned status {resp.status_code}")

        # Check results view
        rec_res_url = f"/recommendations/event/{event.id}/results/?required_role=Technical%20Volunteer&quantity=3"
        resp = client_mgr.get(rec_res_url)
        if resp.status_code != 200:
            errors.append(f"Recommendation results view failed with status {resp.status_code}")
            print(f"  FAILED Recommendation Results: {resp.status_code}")
        else:
            print("  SUCCESS Recommendation Results rendered successfully")

        # Check model status
        resp = client_mgr.get("/recommendations/model-status/")
        if resp.status_code != 200:
            errors.append(f"Recommendation model-status view failed with status {resp.status_code}")
            print(f"  FAILED Recommendation Model-Status: {resp.status_code}")
        else:
            print("  SUCCESS Recommendation Model Status rendered successfully")
    except Exception as e:
        errors.append(f"Recommendation workflow exception: {e}")
        print(f"  EXCEPTION in Recommendation flow: {e}")

    # 3. Test Incident Reporting Flow
    print("\n[3] Testing Incident Workflow...")
    try:
        incident_post_url = f"/incidents/create/{event.id}/"
        resp = client_mgr.post(incident_post_url, {
            'title': 'Test Microphone Battery Exhausted',
            'category': 'TECHNICAL',
            'priority': 'MEDIUM',
            'location_zone': 'Main Stage Left',
            'description': 'Microphone #3 battery depleted during keynote opening.',
        })
        if resp.status_code not in [200, 302]:
            errors.append(f"Incident create POST failed: {resp.status_code}")
            print(f"  FAILED Incident Create: {resp.status_code}")
        else:
            print("  SUCCESS Incident created cleanly")
    except Exception as e:
        errors.append(f"Incident workflow exception: {e}")
        print(f"  EXCEPTION in Incident flow: {e}")

    # 4. Test Task Creation & Status Toggle Flow
    print("\n[4] Testing Team & Task Workflow...")
    team = Team.objects.first()
    if team:
        try:
            task_post_url = f"/operations/teams/{team.id}/tasks/create/"
            resp = client_mgr.post(task_post_url, {
                'title': 'Automated Test Task',
                'description': 'Verification task generated by workflow audit test.',
                'assigned_to': volunteer.id,
                'priority': 'HIGH',
                'due_date': event.start_date,
            })
            if resp.status_code not in [200, 302]:
                errors.append(f"Task create POST failed: {resp.status_code}")
                print(f"  FAILED Task Create: {resp.status_code}")
            else:
                print("  SUCCESS Task created cleanly")

            # Toggle status of first task
            task = Task.objects.first()
            if task:
                toggle_url = f"/operations/tasks/{task.id}/update-status/"
                resp = client_mgr.post(toggle_url, {'status': 'COMPLETED'})
                if resp.status_code not in [200, 302]:
                    errors.append(f"Task status update failed: {resp.status_code}")
                    print(f"  FAILED Task status update: {resp.status_code}")
                else:
                    print("  SUCCESS Task status updated cleanly")
        except Exception as e:
            errors.append(f"Team & Task workflow exception: {e}")
            print(f"  EXCEPTION in Task flow: {e}")

    # 5. Test Volunteer Application Flow
    print("\n[5] Testing Volunteer Application Workflow...")
    client_vol = Client()
    client_vol.force_login(volunteer)
    target_event = Event.objects.exclude(volunteer_applications__volunteer=volunteer).first()
    if target_event:
        try:
            apply_url = f"/operations/apply/{target_event.id}/"
            resp = client_vol.post(apply_url, {
                'preferred_role': 'Technical Support',
                'skills': 'Python, Networking, Audio Systems',
                'experience': 'Volunteered in 2 past events.',
                'motivation': 'Excited to help run this technical event!',
            })
            if resp.status_code not in [200, 302]:
                errors.append(f"Volunteer apply POST failed: {resp.status_code}")
                print(f"  FAILED Volunteer Apply: {resp.status_code}")
            else:
                print(f"  SUCCESS Volunteer application submitted for Event '{target_event.title}'")
        except Exception as e:
            errors.append(f"Volunteer apply exception: {e}")
            print(f"  EXCEPTION in Volunteer Apply flow: {e}")
    else:
        print("  SKIPPED: Volunteer already applied to all existing events.")

    # 6. Test Participant Registration Flow
    print("\n[6] Testing Participant Registration Workflow...")
    client_att = Client()
    client_att.force_login(attendee)
    unreg_event = Event.objects.exclude(registrations__participant=attendee).first()
    if unreg_event:
        try:
            reg_url = f"/events/{unreg_event.id}/register/"
            resp = client_att.post(reg_url, {})
            if resp.status_code not in [200, 302]:
                errors.append(f"Event registration POST failed: {resp.status_code}")
                print(f"  FAILED Event Registration: {resp.status_code}")
            else:
                print(f"  SUCCESS Participant registered for Event '{unreg_event.title}'")
        except Exception as e:
            errors.append(f"Participant registration exception: {e}")
            print(f"  EXCEPTION in Event Registration flow: {e}")
    else:
        print("  SKIPPED: Attendee already registered for all existing events.")

    print("\n" + "=" * 80)
    print(f"WORKFLOW AUDIT FINISHED: {len(errors)} issues encountered.")
    print("=" * 80)
    for idx, err in enumerate(errors, 1):
        print(f"  {idx}. {err}")

    return errors

if __name__ == '__main__':
    test_full_business_workflows()
