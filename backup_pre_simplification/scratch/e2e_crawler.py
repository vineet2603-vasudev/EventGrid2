import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from events.models import Event
from organizations.models import Organization
from operations.models import Team, Task, VolunteerApplication, VolunteerAssignment, VolunteerAvailability, Attendance
from notifications.models import Incident, ManpowerRequest, Notification

def run_accurate_audit():
    print("=" * 80)
    print("STARTING ACCURATE COMPREHENSIVE END-TO-END URL AUDIT")
    print("=" * 80)

    # 1. Fetch reference IDs
    event = Event.objects.first()
    org = Organization.objects.first()
    team = Team.objects.first()
    task = Task.objects.first()
    incident = Incident.objects.first()
    manpower = ManpowerRequest.objects.first()
    app = VolunteerApplication.objects.first()
    assignment = VolunteerAssignment.objects.first()
    avail = VolunteerAvailability.objects.first()
    att = Attendance.objects.first()
    notif = Notification.objects.first()

    ev_id = event.id if event else 1
    org_id = org.id if org else 1
    team_id = team.id if team else 1
    task_id = task.id if task else 1
    inc_id = incident.id if incident else 1
    mp_id = manpower.id if manpower else 1
    app_id = app.id if app else 1
    asgn_id = assignment.id if assignment else 1
    avail_id = avail.id if avail else 1
    att_id = att.id if att else 1
    notif_id = notif.id if notif else 1

    urls_to_test = [
        # Public / Core
        ("/", "Root Redirect/Landing"),
        ("/landing/", "Landing Page"),
        ("/dashboard/", "Main Dashboard"),
        ("/accounts/login/", "Login"),
        ("/accounts/register/", "Register"),
        ("/accounts/profile/", "Profile"),
        ("/accounts/profile/edit/", "Edit Profile"),
        ("/accounts/password/change/", "Password Change"),

        # Organizations
        ("/organizations/", "Organizations List"),
        ("/organizations/create/", "Create Organization"),
        (f"/organizations/{org_id}/", "Organization Detail"),
        (f"/organizations/{org_id}/edit/", "Edit Organization"),

        # Events
        ("/events/", "Events Catalog"),
        ("/events/create/", "Create Event"),
        ("/events/managed/", "Managed Events"),
        ("/events/my-registrations/", "My Registrations"),
        (f"/events/{ev_id}/", "Event Detail"),
        (f"/events/{ev_id}/edit/", "Edit Event"),
        (f"/events/{ev_id}/register/", "Register for Event (GET)"),

        # Operations / Volunteers
        ("/operations/volunteer/", "Volunteer Portal Dashboard"),
        ("/operations/volunteer/history/", "Volunteer History"),
        ("/operations/my-applications/", "My Applications"),
        ("/operations/availability/", "Volunteer Availability List"),
        ("/operations/availability/add/", "Add Availability"),
        (f"/operations/availability/{avail_id}/edit/", "Edit Availability"),
        (f"/operations/apply/{ev_id}/", "Apply for Event"),
        (f"/operations/event/{ev_id}/applications/", "Event Volunteer Applications"),
        (f"/operations/event/{ev_id}/applications/{app_id}/review/", "Review Volunteer Application"),
        ("/operations/assignments/", "My Volunteer Assignments"),
        (f"/operations/assignments/{asgn_id}/", "Assignment Detail"),
        (f"/operations/event/{ev_id}/assign-volunteer/", "Assign Volunteer"),
        (f"/operations/event/{ev_id}/backup-volunteers/", "Backup Volunteers"),
        (f"/operations/event/{ev_id}/teams/", "Event Teams List"),
        (f"/operations/event/{ev_id}/teams/create/", "Create Event Team"),
        (f"/operations/teams/{team_id}/", "Team Detail"),
        (f"/operations/teams/{team_id}/edit/", "Edit Team"),
        (f"/operations/teams/{team_id}/members/", "Team Members"),
        (f"/operations/teams/{team_id}/tasks/", "Team Tasks"),
        (f"/operations/teams/{team_id}/tasks/create/", "Create Task"),
        (f"/operations/tasks/{task_id}/", "Task Detail"),
        (f"/operations/tasks/{task_id}/edit/", "Edit Task"),
        ("/operations/my-tasks/", "My Tasks"),
        (f"/operations/event/{ev_id}/team-dashboard/", "Event Team Operations Dashboard"),
        ("/operations/attendance/", "Attendance Central Dashboard"),
        (f"/operations/attendance/event/{ev_id}/", "Event Attendance"),
        (f"/operations/attendance/{att_id}/", "Attendance Detail"),
        (f"/operations/attendance/{att_id}/correct/", "Attendance Correction"),
        ("/operations/my-attendance/", "My Attendance"),

        # Notifications & Contingencies
        ("/notifications/", "Notifications Center"),
        ("/incidents/", "Incidents List"),
        (f"/incidents/create/{ev_id}/", "Report Incident"),
        (f"/incidents/{inc_id}/", "Incident Detail"),
        ("/manpower/", "Manpower Requests List"),
        (f"/manpower/create/{ev_id}/", "Create Manpower Request"),
        (f"/manpower/{mp_id}/", "Manpower Detail"),

        # Recommendations
        ("/recommendations/", "Recommendation Dashboard"),
        (f"/recommendations/event/{ev_id}/", "Event Recommendation Query"),
        ("/recommendations/model-status/", "Recommendation Model Status"),

        # Reports & Analytics
        ("/reports/", "Reports Dashboard"),
        ("/reports/events/", "Event Reports"),
        ("/reports/events/export/", "Export Event Reports CSV"),
        ("/reports/volunteers/", "Volunteer Reports"),
        ("/reports/volunteers/export/", "Export Volunteer Reports CSV"),
        ("/reports/attendance/", "Attendance Reports"),
        ("/reports/attendance/export/", "Export Attendance Reports CSV"),
        ("/reports/teams-tasks/", "Teams & Tasks Reports"),
        ("/reports/teams-tasks/export/", "Export Teams & Tasks CSV"),
        ("/reports/incidents/", "Incident Reports"),
        ("/reports/incidents/export/", "Export Incident Reports CSV"),
        ("/reports/my-summary/", "My Volunteer Summary"),
        ("/reports/my-summary/export/", "Export My Summary CSV"),
        ("/reports/print/events/", "Print Event Reports"),
        ("/reports/print/volunteers/", "Print Volunteer Reports"),
        ("/reports/print/attendance/", "Print Attendance Reports"),
        ("/reports/print/teams-tasks/", "Print Teams & Tasks Reports"),
        ("/reports/print/incidents/", "Print Incident Reports"),
        ("/reports/print/my-summary/", "Print Personal Summary"),
    ]

    users_to_test = [
        ("Anonymous", None),
        ("SuperAdmin", "admin"),
        ("OrgAdmin", "manager1"),
        ("Manager", "manager2"),
        ("Volunteer", "alex_volunteer"),
        ("Attendee", "student_sam"),
    ]

    critical_errors = []
    warning_errors = []
    total_checks = 0

    for role_name, username in users_to_test:
        client = Client()
        if username:
            user = User.objects.filter(username=username).first()
            if not user:
                print(f"Skipping {role_name}: user {username} not found")
                continue
            client.force_login(user)

        print(f"\n---> Testing Role: {role_name} (User: {username or 'Guest'})")
        for path, desc in urls_to_test:
            total_checks += 1
            try:
                resp = client.get(path, follow=False)
                status = resp.status_code

                if status == 500:
                    critical_errors.append({
                        'role': role_name,
                        'path': path,
                        'desc': desc,
                        'status': 500,
                        'error': 'Internal Server Error (500)'
                    })
                    print(f"  [CRITICAL 500] {path} ({desc})")
                elif status == 404:
                    warning_errors.append({
                        'role': role_name,
                        'path': path,
                        'desc': desc,
                        'status': 404,
                        'error': 'Not Found (404)'
                    })
                    print(f"  [404 NOT FOUND] {path} ({desc})")
                elif status in [301, 302]:
                    # Follow redirect to see where it lands
                    f_resp = client.get(path, follow=True)
                    if f_resp.status_code == 500:
                        critical_errors.append({
                            'role': role_name,
                            'path': path,
                            'desc': desc,
                            'status': 500,
                            'error': f'Redirect chain resulted in 500: {f_resp.redirect_chain}'
                        })
                        print(f"  [CRITICAL 500 on REDIRECT] {path} -> {f_resp.redirect_chain}")
                elif status == 200:
                    # Verify CSV if applicable
                    if 'export' in path:
                        if 'text/csv' not in resp.get('Content-Type', ''):
                            print(f"  [WARN CSV] {path} did not return text/csv Content-Type")
            except Exception as e:
                critical_errors.append({
                    'role': role_name,
                    'path': path,
                    'desc': desc,
                    'status': 'EXCEPTION',
                    'error': str(e)
                })
                print(f"  [EXCEPTION] {path} ({desc}): {e}")

    print("\n" + "=" * 80)
    print(f"SUMMARY: Checks: {total_checks} | Critical Errors: {len(critical_errors)} | Warnings: {len(warning_errors)}")
    print("=" * 80)
    if critical_errors:
        print("\nCRITICAL ERRORS:")
        for idx, err in enumerate(critical_errors, 1):
            print(f"  {idx}. [{err['role']}] {err['path']} ({err['desc']}) -> {err['error']}")
    else:
        print("\n✔ ZERO CRITICAL ERRORS (500s or exceptions) ACROSS ALL TESTED ROLES!")

    if warning_errors:
        print("\nWARNINGS (404s):")
        for idx, w in enumerate(warning_errors, 1):
            print(f"  {idx}. [{w['role']}] {w['path']} ({w['desc']}) -> {w['status']}")

    return critical_errors, warning_errors

if __name__ == '__main__':
    run_accurate_audit()
