"""
Unit and integration tests for the Reports & Analytics Module in EventGrid.
Tests data scoping, multi-tenant isolation, aggregations, volunteer hours calculation,
punctuality metrics, task completion rates, MTTR, CSV streaming, and printable views.
"""
import datetime
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from events.models import Event, EventRegistration
from notifications.models import Incident, ManpowerRequest
from operations.models import (
    VolunteerApplication,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from organizations.models import Organization, Department, Club, Membership
from reports.scoping import get_scoped_events, is_manager_or_admin
from reports.services import (
    get_overview_metrics,
    get_event_reports,
    get_volunteer_reports,
    get_attendance_reports,
    get_team_task_reports,
    get_incident_reports,
    get_personal_volunteer_summary,
)


class ReportsAndAnalyticsTests(TestCase):
    """
    Comprehensive test suite for the Reports & Analytics Module.
    """

    def setUp(self):
        self.client = Client()

        # 1. Users
        self.superuser = User.objects.create_superuser(
            username='rep_superuser',
            password='Password123!',
            email='super@eventgrid.org'
        )
        self.admin_org1 = User.objects.create_user(
            username='rep_admin1',
            password='Password123!',
            email='admin1@org1.org'
        )
        self.admin_org2 = User.objects.create_user(
            username='rep_admin2',
            password='Password123!',
            email='admin2@org2.org'
        )
        self.club_mgr = User.objects.create_user(
            username='rep_club_mgr',
            password='Password123!',
            email='clubmgr@org1.org'
        )
        self.volunteer = User.objects.create_user(
            username='rep_volunteer',
            password='Password123!',
            email='vol@eventgrid.org',
            first_name='Vicky',
            last_name='Volunteer'
        )

        # Ensure profiles exist
        UserProfile.objects.get_or_create(user=self.volunteer, defaults={'skills': 'Stage, Audio'})

        # 2. Organizations
        self.org1 = Organization.objects.create(
            name='Alpha University',
            contact_email='info@alpha.edu'
        )
        self.org2 = Organization.objects.create(
            name='Beta Institute',
            contact_email='info@beta.edu'
        )

        # 3. Club in Org 1
        self.club = Club.objects.create(
            organization=self.org1,
            name='Robotics Guild'
        )

        # 4. Memberships
        Membership.objects.create(
            user=self.admin_org1,
            organization=self.org1,
            role='ADMIN',
            is_active=True
        )
        Membership.objects.create(
            user=self.admin_org2,
            organization=self.org2,
            role='ADMIN',
            is_active=True
        )
        Membership.objects.create(
            user=self.club_mgr,
            organization=self.org1,
            club=self.club,
            role='MANAGER',
            is_active=True
        )
        Membership.objects.create(
            user=self.volunteer,
            organization=self.org1,
            role='VOLUNTEER',
            is_active=True
        )

        # 5. Events
        self.today = timezone.now().date()
        self.event_org1_club = Event.objects.create(
            organization=self.org1,
            organizer_club=self.club,
            created_by=self.admin_org1,
            title='RoboFest 2026',
            description='National Robotics Festival',
            category='TECHNICAL',
            status='PUBLISHED',
            start_date=self.today + datetime.timedelta(days=5),
            end_date=self.today + datetime.timedelta(days=7),
            start_time=datetime.time(9, 0),
            end_time=datetime.time(17, 0)
        )
        self.event_org1_general = Event.objects.create(
            organization=self.org1,
            created_by=self.admin_org1,
            title='Alpha Annual Cultural Meet',
            description='Cultural Fest',
            category='CULTURAL',
            status='COMPLETED',
            start_date=self.today - datetime.timedelta(days=10),
            end_date=self.today - datetime.timedelta(days=8),
            start_time=datetime.time(10, 0),
            end_time=datetime.time(18, 0)
        )
        self.event_org2 = Event.objects.create(
            organization=self.org2,
            created_by=self.admin_org2,
            title='Beta Tech Expo',
            description='Annual Expo',
            category='TECHNICAL',
            status='PUBLISHED',
            start_date=self.today + datetime.timedelta(days=20),
            end_date=self.today + datetime.timedelta(days=22),
            start_time=datetime.time(9, 0),
            end_time=datetime.time(17, 0)
        )

        # 6. Registrations
        EventRegistration.objects.create(
            event=self.event_org1_club,
            participant=self.volunteer
        )

        # 7. Applications & Assignments
        self.app = VolunteerApplication.objects.create(
            event=self.event_org1_club,
            volunteer=self.volunteer,
            skills='AV Tech, Crowd Coordination',
            preferred_role='Tech Runner',
            status='APPROVED',
            reviewed_by=self.admin_org1,
            reviewed_at=timezone.now()
        )
        self.assignment = VolunteerAssignment.objects.create(
            event=self.event_org1_club,
            volunteer=self.volunteer,
            assigned_role='Tech Runner',
            start_date=self.event_org1_club.start_date,
            end_date=self.event_org1_club.end_date,
            start_time=self.event_org1_club.start_time,
            end_time=self.event_org1_club.end_time,
            status='CONFIRMED',
            assigned_by=self.admin_org1
        )

        # 8. Operational Team & Task
        self.team = Team.objects.create(
            event=self.event_org1_club,
            name='Audio Visual Tech Squad',
            description='Handling stage lights and microphones'
        )
        self.membership_team = TeamMembership.objects.create(
            team=self.team,
            volunteer=self.volunteer,
            role='TEAM_MEMBER',
            is_active=True
        )
        self.task1 = Task.objects.create(
            event=self.event_org1_club,
            team=self.team,
            assigned_to=self.volunteer,
            assigned_by=self.admin_org1,
            title='Check microphone frequencies',
            priority='HIGH',
            status='COMPLETED'
        )
        self.task2 = Task.objects.create(
            event=self.event_org1_club,
            team=self.team,
            assigned_to=self.volunteer,
            assigned_by=self.admin_org1,
            title='Configure main soundboard',
            priority='MEDIUM',
            status='IN_PROGRESS'
        )

        # 9. Attendance with check-in/out timestamps
        ci_time = timezone.now().replace(hour=8, minute=50, second=0, microsecond=0)
        co_time = ci_time + datetime.timedelta(hours=4, minutes=30)  # 4.5 hours
        self.attendance = Attendance.objects.create(
            event=self.event_org1_club,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.event_org1_club.start_date,
            check_in_time=ci_time,
            check_out_time=co_time,
            status='PRESENT'
        )

        # 10. Incident with resolution time
        inc_created = timezone.now() - datetime.timedelta(hours=3)
        inc_resolved = timezone.now() - datetime.timedelta(hours=1)  # 2.0 hours MTTR
        self.incident = Incident.objects.create(
            event=self.event_org1_club,
            reported_by=self.volunteer,
            title='Stage 1 Mic Feedback',
            description='Acoustic feedback loop on wireless mic',
            category='TECHNICAL',
            priority='HIGH',
            status='RESOLVED',
            location_zone='Main Auditorium',
            resolved_at=inc_resolved
        )
        # Manually backdate created_at for accurate resolution test
        Incident.objects.filter(pk=self.incident.pk).update(created_at=inc_created)

        # 11. Manpower Request
        self.manpower = ManpowerRequest.objects.create(
            event=self.event_org1_club,
            requested_by=self.admin_org1,
            team=self.team,
            required_role='Backup Cable Runner',
            location_zone='Stage Left',
            quantity=2,
            reporting_date=self.event_org1_club.start_date,
            reporting_time=datetime.time(9, 30),
            status='OPEN'
        )

    # ==========================================================================
    # 1. Scoping & Multi-Tenant Isolation Tests
    # ==========================================================================

    def test_01_scoping_superuser_full_access(self):
        """Superusers must have full cross-organization visibility."""
        scoped = get_scoped_events(self.superuser)
        self.assertEqual(scoped.count(), 3)
        self.assertTrue(is_manager_or_admin(self.superuser))

    def test_02_scoping_org_admin_isolation(self):
        """Organization Admin must only see events from their organization."""
        scoped_admin1 = get_scoped_events(self.admin_org1)
        self.assertEqual(scoped_admin1.count(), 2)
        self.assertIn(self.event_org1_club, scoped_admin1)
        self.assertIn(self.event_org1_general, scoped_admin1)
        self.assertNotIn(self.event_org2, scoped_admin1)

        scoped_admin2 = get_scoped_events(self.admin_org2)
        self.assertEqual(scoped_admin2.count(), 1)
        self.assertIn(self.event_org2, scoped_admin2)
        self.assertNotIn(self.event_org1_club, scoped_admin2)

    def test_03_scoping_club_manager_isolation(self):
        """Club Manager must only see events organized by their specific club."""
        scoped = get_scoped_events(self.club_mgr)
        self.assertEqual(scoped.count(), 1)
        self.assertIn(self.event_org1_club, scoped)
        self.assertNotIn(self.event_org1_general, scoped)
        self.assertNotIn(self.event_org2, scoped)

    def test_04_volunteer_restricted_from_manager_reports(self):
        """Volunteers cannot access managerial reports; trying directly returns 403."""
        self.client.force_login(self.volunteer)

        # 403 on manager endpoints
        endpoints = [
            reverse('reports:event_reports'),
            reverse('reports:volunteer_reports'),
            reverse('reports:attendance_reports'),
            reverse('reports:team_task_reports'),
            reverse('reports:incident_reports'),
            reverse('reports:export_event_reports_csv'),
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, f"Endpoint {url} should return 403 for volunteer")

        # Visiting the dashboard /reports/ redirects cleanly to personal summary
        response_dash = self.client.get(reverse('reports:reports_dashboard'))
        self.assertRedirects(response_dash, reverse('reports:my_volunteer_summary'))

    def test_05_volunteer_personal_summary_access(self):
        """Volunteers can freely view and export their personal volunteer summary."""
        self.client.force_login(self.volunteer)
        response = self.client.get(reverse('reports:my_volunteer_summary'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My Personal Volunteer Summary')
        self.assertContains(response, '4.5 hrs')

    # ==========================================================================
    # 2. Executive Overview Metrics Calculations
    # ==========================================================================

    def test_06_overview_metrics_calculations(self):
        """Verify cross-module mathematical aggregations for scoped events."""
        scoped = get_scoped_events(self.admin_org1)
        overview = get_overview_metrics(scoped)

        self.assertEqual(overview['total_events'], 2)
        self.assertEqual(overview['published_events'], 1)
        self.assertEqual(overview['completed_events'], 1)
        self.assertEqual(overview['upcoming_events'], 1)
        self.assertEqual(overview['cancelled_events'], 0)
        self.assertEqual(overview['total_registrations'], 1)
        self.assertEqual(overview['total_applications'], 1)
        self.assertEqual(overview['approved_applications'], 1)
        self.assertEqual(overview['active_assignments'], 1)
        self.assertEqual(overview['total_teams'], 1)
        self.assertEqual(overview['total_tasks'], 2)
        self.assertEqual(overview['completed_tasks'], 1)
        self.assertEqual(overview['task_completion_rate'], 50.0)
        self.assertEqual(overview['total_attendance'], 1)
        self.assertEqual(overview['present_attendance'], 1)
        self.assertEqual(overview['attendance_rate'], 100.0)
        self.assertEqual(overview['total_incidents'], 1)
        self.assertEqual(overview['resolved_incidents'], 1)
        self.assertEqual(overview['open_incidents'], 0)
        self.assertEqual(overview['total_manpower_requests'], 1)
        self.assertEqual(overview['open_manpower_requests'], 1)

    # ==========================================================================
    # 3. Event Reports & Filtering
    # ==========================================================================

    def test_07_event_reports_and_date_filtering(self):
        """Test event filtering by date and category."""
        scoped = get_scoped_events(self.admin_org1)

        # Filter by Technical category
        data_tech = get_event_reports(scoped, filters={'category': 'TECHNICAL'})
        self.assertEqual(len(data_tech), 1)
        self.assertEqual(data_tech[0]['event'].title, 'RoboFest 2026')
        self.assertEqual(data_tech[0]['tasks_completed'], 1)
        self.assertEqual(data_tech[0]['tasks_total'], 2)
        self.assertEqual(data_tech[0]['task_rate'], 50.0)

        # Filter by date range covering cultural meet
        past_date = (self.today - datetime.timedelta(days=15)).isoformat()
        mid_date = (self.today - datetime.timedelta(days=5)).isoformat()
        data_past = get_event_reports(scoped, filters={'date_from': past_date, 'date_to': mid_date})
        self.assertEqual(len(data_past), 1)
        self.assertEqual(data_past[0]['event'].title, 'Alpha Annual Cultural Meet')

        # Filter by organizing club
        data_club = get_event_reports(scoped, filters={'club_id': self.club.id})
        self.assertEqual(len(data_club), 1)
        self.assertEqual(data_club[0]['event'].title, 'RoboFest 2026')

        # Filter by event ID
        data_ev = get_event_reports(scoped, filters={'event_id': self.event_org1_club.id})
        self.assertEqual(len(data_ev), 1)
        self.assertEqual(data_ev[0]['event'].title, 'RoboFest 2026')

    def test_08_event_reports_csv_export(self):
        """Test CSV export stream for events report."""
        self.client.force_login(self.admin_org1)
        url = reverse('reports:export_event_reports_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        self.assertIn('attachment; filename="event_reports.csv"', response['Content-Disposition'])

        content = response.content.decode('utf-8')
        self.assertIn('RoboFest 2026', content)
        self.assertIn('Event ID', content)
        self.assertIn('Task Completion Rate (%)', content)

    # ==========================================================================
    # 4. Volunteer Reports & Service Hours
    # ==========================================================================

    def test_09_volunteer_reports_and_hour_calculation(self):
        """Verify individual volunteer service hour calculation from attendance timestamps."""
        scoped = get_scoped_events(self.admin_org1)
        vol_data = get_volunteer_reports(scoped)

        self.assertEqual(len(vol_data), 1)
        record = vol_data[0]
        self.assertEqual(record['user'].username, 'rep_volunteer')
        self.assertEqual(record['total_hours'], 4.5)  # 4h 30m
        self.assertEqual(record['completed_tasks'], 1)
        self.assertEqual(record['approved_applications'], 1)
        self.assertEqual(record['active_assignments'], 1)
        self.assertEqual(record['rejected_applications'], 0)
        self.assertEqual(record['assigned_event_titles'], 'RoboFest 2026')

    def test_10_volunteer_reports_csv_export(self):
        """Test volunteer reports CSV export."""
        self.client.force_login(self.admin_org1)
        url = reverse('reports:export_volunteer_reports_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content.decode('utf-8')
        self.assertIn('rep_volunteer', content)
        self.assertIn('4.5', content)

    # ==========================================================================
    # 5. Attendance Reports & Punctuality
    # ==========================================================================

    def test_11_attendance_reports_and_punctuality_metrics(self):
        """Verify attendance breakdown and punctuality ratios."""
        scoped = get_scoped_events(self.admin_org1)
        att_data = get_attendance_reports(scoped)

        self.assertEqual(len(att_data['records']), 1)
        self.assertEqual(att_data['records'][0]['duration_hours'], 4.5)
        self.assertEqual(att_data['summary']['total_count'], 1)
        self.assertEqual(att_data['summary']['present_count'], 1)
        self.assertEqual(att_data['summary']['present_pct'], 100.0)
        self.assertEqual(att_data['summary']['total_assigned_volunteers'], 1)
        self.assertEqual(att_data['summary']['total_hours_sum'], 4.5)

        # Filter by volunteer
        att_vol = get_attendance_reports(scoped, filters={'volunteer_id': self.volunteer.id})
        self.assertEqual(len(att_vol['records']), 1)

    def test_12_attendance_reports_csv_export(self):
        """Test attendance reports CSV export."""
        self.client.force_login(self.admin_org1)
        url = reverse('reports:export_attendance_reports_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content.decode('utf-8')
        self.assertIn('RoboFest 2026', content)
        self.assertIn('rep_volunteer', content)
        self.assertIn('Present', content)

    # ==========================================================================
    # 6. Team & Task Reports
    # ==========================================================================

    def test_13_team_task_reports_and_velocity(self):
        """Verify squad metrics, task status breakdown and completion rates."""
        scoped = get_scoped_events(self.admin_org1)
        data = get_team_task_reports(scoped)

        self.assertEqual(len(data['team_reports']), 1)
        team_rep = data['team_reports'][0]
        self.assertEqual(team_rep['team'].name, 'Audio Visual Tech Squad')
        self.assertEqual(team_rep['total_tasks'], 2)
        self.assertEqual(team_rep['completed_tasks'], 1)
        self.assertEqual(team_rep['completion_rate'], 50.0)

        # Global task summary
        self.assertEqual(data['task_summary']['total_teams'], 1)
        self.assertEqual(data['task_summary']['total_assigned_members'], 1)
        self.assertEqual(data['task_summary']['total'], 2)
        self.assertEqual(data['task_summary']['completed'], 1)
        self.assertEqual(data['task_summary']['in_progress'], 1)
        self.assertEqual(data['task_summary']['priority']['high'], 1)
        self.assertEqual(data['task_summary']['priority']['medium'], 1)

    def test_14_team_task_reports_csv_export(self):
        """Test team and task reports CSV export."""
        self.client.force_login(self.admin_org1)
        url = reverse('reports:export_team_task_reports_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content.decode('utf-8')
        self.assertIn('Audio Visual Tech Squad', content)
        self.assertIn('50.0%', content)

    # ==========================================================================
    # 7. Incident & Contingency Reports (MTTR)
    # ==========================================================================

    def test_15_incident_reports_mttr_and_manpower(self):
        """Verify Mean Time To Resolution (MTTR) and manpower request tallies."""
        scoped = get_scoped_events(self.admin_org1)
        data = get_incident_reports(scoped)

        self.assertEqual(len(data['incident_items']), 1)
        inc_item = data['incident_items'][0]
        self.assertEqual(inc_item['incident'].title, 'Stage 1 Mic Feedback')
        self.assertEqual(inc_item['resolution_time_hours'], 2.0)

        summary = data['summary']
        self.assertEqual(summary['total'], 1)
        self.assertEqual(summary['resolved'], 1)
        self.assertEqual(summary['avg_resolution_time_hours'], 2.0)
        self.assertEqual(summary['by_category']['TECHNICAL'], 1)
        self.assertEqual(summary['by_priority']['HIGH'], 1)
        self.assertEqual(summary['manpower']['total_requests'], 1)
        self.assertEqual(summary['manpower']['open_requests'], 1)
        self.assertEqual(summary['manpower']['total_requested_volunteers'], 2)

    def test_16_incident_reports_csv_export(self):
        """Test incident reports CSV export."""
        self.client.force_login(self.admin_org1)
        url = reverse('reports:export_incident_reports_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content.decode('utf-8')
        self.assertIn('Stage 1 Mic Feedback', content)
        self.assertIn('2.0', content)

    # ==========================================================================
    # 8. Personal Summary & Exports
    # ==========================================================================

    def test_17_personal_summary_csv_export(self):
        """Test self-service personal volunteer summary CSV export."""
        self.client.force_login(self.volunteer)
        url = reverse('reports:export_my_summary_csv')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content.decode('utf-8')
        self.assertIn('rep_volunteer', content)
        self.assertIn('Total Hours Volunteered,4.5', content)
        self.assertIn('RoboFest 2026', content)

    # ==========================================================================
    # 9. Printable View Rendering
    # ==========================================================================

    def test_18_printable_views_rendering(self):
        """Verify printable layouts render successfully for all report types."""
        self.client.force_login(self.admin_org1)
        types = ['overview', 'events', 'volunteers', 'attendance', 'teams-tasks', 'incidents']
        for rtype in types:
            url = reverse('reports:printable_report', kwargs={'report_type': rtype})
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Printable report {rtype} failed to render")
            self.assertContains(res, 'EventGrid')

        # Volunteer personal printable summary
        self.client.force_login(self.volunteer)
        url_my = reverse('reports:printable_report', kwargs={'report_type': 'my-summary'})
        res_my = self.client.get(url_my)
        self.assertEqual(res_my.status_code, 200)
        self.assertContains(res_my, 'Personal Volunteer Summary')
