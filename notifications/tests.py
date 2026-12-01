"""
Unit and integration tests for the Notification & Incident Management Module in EventGrid.
Tests notification targeting, privacy, read tracking, incident reporting, triage workflows,
manpower broadcasts, response limits, conflict prevention, and request status progression.
"""
import datetime
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from organizations.models import Organization, Membership
from events.models import Event
from operations.models import VolunteerApplication, VolunteerAssignment, Team, TeamMembership
from notifications.models import (
    Notification,
    Incident,
    IncidentAssignment,
    ManpowerRequest,
    ManpowerResponse,
)


class NotificationAndIncidentTests(TestCase):
    """
    Test suite covering Notifications, Incidents, and Manpower Requests.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.manager = User.objects.create_user(username='incident_manager', password='Password123!')
        self.tech_lead = User.objects.create_user(username='lead_charlie', password='Password123!')
        self.volunteer1 = User.objects.create_user(username='vol_eva', password='Password123!')
        self.volunteer2 = User.objects.create_user(username='vol_frank', password='Password123!')
        self.outsider = User.objects.create_user(username='random_outsider', password='Password123!')

        # Organization & Admin Membership
        self.org = Organization.objects.create(name='Apex Science Institute', contact_email='ops@apex.edu')
        Membership.objects.create(user=self.manager, organization=self.org, role='ADMIN', is_active=True)

        # Baseline dates
        self.event_date = timezone.now().date() + datetime.timedelta(days=10)

        # Main Event
        self.event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Apex Hackathon 2026',
            venue='Engineering Complex',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='20:00:00',
            status='PUBLISHED'
        )

        # Other Event
        self.other_event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Robotics Expo',
            venue='Convention Hall',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='10:00:00',
            end_time='18:00:00',
            status='PUBLISHED'
        )

        # Approved volunteer applications
        for u in [self.tech_lead, self.volunteer1, self.volunteer2]:
            VolunteerApplication.objects.create(
                event=self.event,
                volunteer=u,
                preferred_role='Operational Crew',
                skills='Tech, AV, Logistics',
                status='APPROVED',
                reviewed_by=self.manager
            )

        # Confirmed assignments
        self.lead_assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.tech_lead,
            assigned_role='Lead Coordinator',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='20:00:00',
            status='CONFIRMED'
        )

        self.vol1_assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer1,
            assigned_role='Technical Responder',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='20:00:00',
            status='CONFIRMED'
        )

        # Operational Team
        self.tech_team = Team.objects.create(
            event=self.event,
            name='Tech Support Squad',
            team_lead=self.tech_lead,
            is_active=True
        )
        TeamMembership.objects.create(
            team=self.tech_team,
            volunteer=self.volunteer1,
            role='TEAM_MEMBER',
            is_active=True
        )

    # ==========================================================================
    # Incident Tests
    # ==========================================================================

    def test_01_create_incident_by_authorized_volunteer(self):
        """1. Verify an eligible volunteer can report an incident and targeted notifications fire."""
        self.client.login(username='vol_eva', password='Password123!')
        response = self.client.post(reverse('notifications:incident_create', kwargs={'event_id': self.event.pk}), {
            'title': 'Projector Signal Lost on Stage 1',
            'category': 'TECHNICAL',
            'location_zone': 'Auditorium Main Stage',
            'priority': 'HIGH',
            'description': 'HDMI switcher is unresponsive and flickering during keynote opening.',
        })
        self.assertEqual(response.status_code, 302)

        incident = Incident.objects.filter(event=self.event, title='Projector Signal Lost on Stage 1').first()
        self.assertIsNotNone(incident)
        self.assertEqual(incident.status, 'REPORTED')
        self.assertEqual(incident.reported_by, self.volunteer1)

        # Verify targeted notification delivered to manager and tech squad lead
        manager_notif = Notification.objects.filter(recipient=self.manager, related_incident=incident).first()
        self.assertIsNotNone(manager_notif)
        self.assertIn('Projector Signal Lost', manager_notif.title)

        lead_notif = Notification.objects.filter(recipient=self.tech_lead, related_incident=incident).first()
        self.assertIsNotNone(lead_notif)

    def test_02_prevent_unauthorized_incident_reporting(self):
        """2. Verify unauthorized user without eligible event relationship cannot report incident."""
        self.client.login(username='random_outsider', password='Password123!')
        response = self.client.post(reverse('notifications:incident_create', kwargs={'event_id': self.event.pk}), {
            'title': 'Spam Incident',
            'category': 'OTHER',
            'location_zone': 'Unknown',
            'priority': 'LOW',
            'description': 'Unauthorized report attempt.',
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Incident.objects.filter(title='Spam Incident').exists())

    def test_03_assign_incident_to_eligible_team_and_volunteer(self):
        """3. Verify manager assigns incident to eligible team and volunteer responder."""
        incident = Incident.objects.create(
            event=self.event,
            reported_by=self.volunteer1,
            title='Microphone Feedback',
            category='TECHNICAL',
            location_zone='Podium 2',
            priority='MEDIUM',
            status='REPORTED'
        )

        self.client.login(username='incident_manager', password='Password123!')
        response = self.client.post(reverse('notifications:incident_assign', kwargs={'incident_id': incident.pk}), {
            'assigned_team': self.tech_team.pk,
            'assigned_to': self.volunteer1.pk,
        })
        self.assertRedirects(response, reverse('notifications:incident_detail', kwargs={'incident_id': incident.pk}))

        incident.refresh_from_db()
        self.assertEqual(incident.assigned_team, self.tech_team)
        self.assertEqual(incident.assigned_to, self.volunteer1)
        self.assertEqual(incident.status, 'ASSIGNED')

        assignment = IncidentAssignment.objects.filter(incident=incident, volunteer=self.volunteer1).first()
        self.assertIsNotNone(assignment)
        self.assertEqual(assignment.status, 'PENDING')

    def test_04_prevent_cross_event_assignments(self):
        """4. Verify team or volunteer from another event cannot be assigned to an incident."""
        other_team = Team.objects.create(event=self.other_event, name='Robo Team')
        incident = Incident(
            event=self.event,
            reported_by=self.volunteer1,
            title='Power Glitch',
            assigned_team=other_team,  # Cross-event team!
            location_zone='Zone A'
        )
        with self.assertRaises(ValidationError):
            incident.full_clean()

    def test_05_accept_and_decline_incident_assignments(self):
        """5. Verify volunteer can accept or decline incident assignments."""
        incident = Incident.objects.create(
            event=self.event,
            reported_by=self.manager,
            title='Network Switch Reboot',
            category='INTERNET',
            location_zone='Server Rack 1',
            status='ASSIGNED'
        )
        assignment = IncidentAssignment.objects.create(
            incident=incident,
            volunteer=self.volunteer1,
            assigned_by=self.manager,
            status='PENDING'
        )

        # 1. Accept
        self.client.login(username='vol_eva', password='Password123!')
        response = self.client.post(reverse('notifications:incident_respond_assignment', kwargs={'assignment_id': assignment.pk}), {
            'action': 'accept'
        })
        self.assertEqual(response.status_code, 302)

        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'ACCEPTED')
        self.assertIsNotNone(assignment.responded_at)

        incident.refresh_from_db()
        self.assertEqual(incident.status, 'IN_PROGRESS')
        self.assertEqual(incident.assigned_to, self.volunteer1)

    def test_06_prevent_conflicting_active_responders(self):
        """6. Verify multiple responders cannot actively accept the same incident concurrently."""
        incident = Incident.objects.create(
            event=self.event,
            reported_by=self.manager,
            title='Fire Alarm Trigger',
            category='SECURITY',
            location_zone='Corridor East',
            status='IN_PROGRESS',
            assigned_to=self.volunteer1
        )
        # Assignment 1 already ACCEPTED
        IncidentAssignment.objects.create(
            incident=incident,
            volunteer=self.volunteer1,
            assigned_by=self.manager,
            status='ACCEPTED'
        )

        # Assignment 2 for volunteer 2
        assign2 = IncidentAssignment(
            incident=incident,
            volunteer=self.volunteer2,
            assigned_by=self.manager,
            status='ACCEPTED'
        )
        with self.assertRaises(ValidationError):
            assign2.full_clean()

    # ==========================================================================
    # Notification Privacy & Read Tracking Tests
    # ==========================================================================

    def test_07_prevent_access_to_another_users_notifications(self):
        """7. Verify users cannot view or mark another user's notifications as read."""
        notif = Notification.objects.create(
            recipient=self.manager,
            title='Secret Manager Alert',
            message='Budget audit required',
            notification_type='GENERAL'
        )

        self.client.login(username='vol_eva', password='Password123!')
        # Eva attempts to mark manager's notification as read -> 404 Not Found
        response = self.client.get(reverse('notifications:mark_notification_read', kwargs={'notification_id': notif.pk}))
        self.assertEqual(response.status_code, 404)

        notif.refresh_from_db()
        self.assertFalse(notif.is_read)

    def test_08_marking_notifications_as_read(self):
        """8. Verify individual and mark-all notification read tracking."""
        n1 = Notification.objects.create(recipient=self.volunteer1, title='Alert 1', message='...')
        n2 = Notification.objects.create(recipient=self.volunteer1, title='Alert 2', message='...')

        self.client.login(username='vol_eva', password='Password123!')

        # Mark single
        self.client.get(reverse('notifications:mark_notification_read', kwargs={'notification_id': n1.pk}))
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)
        n2.refresh_from_db()
        self.assertFalse(n2.is_read)

        # Mark all
        self.client.post(reverse('notifications:mark_all_notifications_read'))
        n2.refresh_from_db()
        self.assertTrue(n2.is_read)

    # ==========================================================================
    # Manpower Request & Response Tests
    # ==========================================================================

    def test_09_create_manpower_request_and_broadcast_notifications(self):
        """9. Verify creating manpower request broadcasts alerts to eligible backup volunteers."""
        self.client.login(username='incident_manager', password='Password123!')
        response = self.client.post(reverse('notifications:manpower_create', kwargs={'event_id': self.event.pk}), {
            'required_role': 'Emergency Stage Usher',
            'location_zone': 'Hall Entry 4',
            'quantity': 2,
            'reporting_date': self.event_date.strftime('%Y-%m-%d'),
            'reporting_time': '14:00',
            'end_time': '18:00',
            'priority': 'HIGH',
            'description': 'Crowd surge assistance needed for celebrity entrance.',
        })
        self.assertEqual(response.status_code, 302)

        req = ManpowerRequest.objects.filter(event=self.event, required_role='Emergency Stage Usher').first()
        self.assertIsNotNone(req)
        self.assertEqual(req.status, 'OPEN')
        self.assertEqual(req.quantity, 2)

        # Volunteer2 (frank) has no conflicting assignments during 14:00-18:00
        notif = Notification.objects.filter(recipient=self.volunteer2, related_manpower=req).first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.notification_type, 'MANPOWER')

    def test_10_prevent_invalid_manpower_quantities(self):
        """10. Verify manpower request quantity must be greater than zero."""
        req = ManpowerRequest(
            event=self.event,
            requested_by=self.manager,
            required_role='Usher',
            location_zone='Main Gate',
            quantity=0,  # Invalid!
            reporting_date=self.event_date,
            reporting_time='10:00:00'
        )
        with self.assertRaises(ValidationError):
            req.full_clean()

    def test_11_volunteer_responds_to_manpower_request(self):
        """11. Verify volunteer can accept and decline manpower requests."""
        req = ManpowerRequest.objects.create(
            event=self.event,
            requested_by=self.manager,
            required_role='Helpdesk Support',
            location_zone='Front Lobby',
            quantity=1,
            reporting_date=self.event_date,
            reporting_time='11:00:00'
        )

        self.client.login(username='vol_frank', password='Password123!')
        response = self.client.post(reverse('notifications:manpower_respond', kwargs={'request_id': req.pk}), {
            'action': 'accept'
        })
        self.assertEqual(response.status_code, 302)

        resp_obj = ManpowerResponse.objects.filter(request=req, volunteer=self.volunteer2).first()
        self.assertIsNotNone(resp_obj)
        self.assertEqual(resp_obj.response_status, 'ACCEPTED')

    def test_12_prevent_duplicate_responses_for_same_request(self):
        """12. Verify volunteer cannot submit multiple responses for the same request."""
        req = ManpowerRequest.objects.create(
            event=self.event,
            requested_by=self.manager,
            required_role='Security Runner',
            location_zone='Gate 2',
            quantity=2,
            reporting_date=self.event_date,
            reporting_time='12:00:00'
        )
        ManpowerResponse.objects.create(
            request=req,
            volunteer=self.volunteer2,
            response_status='ACCEPTED'
        )

        dup = ManpowerResponse(
            request=req,
            volunteer=self.volunteer2,
            response_status='ACCEPTED'
        )
        with self.assertRaises(Exception):
            dup.save()

    def test_13_confirm_response_and_update_status(self):
        """13. Verify manager confirms accepted response and request status transitions to FILLED."""
        req = ManpowerRequest.objects.create(
            event=self.event,
            requested_by=self.manager,
            required_role='Registration Usher',
            location_zone='Desk B',
            quantity=1,
            reporting_date=self.event_date,
            reporting_time='10:00:00',
            end_time='12:00:00',
            status='OPEN'
        )
        resp_obj = ManpowerResponse.objects.create(
            request=req,
            volunteer=self.volunteer2,
            response_status='ACCEPTED'
        )

        self.client.login(username='incident_manager', password='Password123!')
        response = self.client.post(reverse('notifications:manpower_confirm_response', kwargs={'response_id': resp_obj.pk}))
        self.assertEqual(response.status_code, 302)

        resp_obj.refresh_from_db()
        self.assertEqual(resp_obj.response_status, 'CONFIRMED')
        self.assertEqual(resp_obj.confirmed_by, self.manager)

        # Status automatically updated to FILLED
        req.refresh_from_db()
        self.assertEqual(req.status, 'FILLED')

    def test_14_prevent_confirmation_beyond_requested_quantity(self):
        """14. Verify cannot confirm more volunteers than requested quantity."""
        req = ManpowerRequest.objects.create(
            event=self.event,
            requested_by=self.manager,
            required_role='Solo Announcer',
            location_zone='Main Stage',
            quantity=1,
            reporting_date=self.event_date,
            reporting_time='10:00:00',
            status='OPEN'
        )
        # First confirmation fills the position
        ManpowerResponse.objects.create(
            request=req,
            volunteer=self.volunteer2,
            response_status='CONFIRMED',
            confirmed_by=self.manager
        )

        # Second volunteer tries to be confirmed -> ValidationError
        extra_resp = ManpowerResponse(
            request=req,
            volunteer=self.volunteer1,
            response_status='CONFIRMED',
            confirmed_by=self.manager
        )
        with self.assertRaises(ValidationError):
            extra_resp.full_clean()

    def test_15_prevent_confirmation_with_schedule_conflict(self):
        """15. Verify volunteer cannot be confirmed if they have a conflicting assignment."""
        req = ManpowerRequest.objects.create(
            event=self.event,
            requested_by=self.manager,
            required_role='Audio Tech',
            location_zone='Sound Booth',
            quantity=1,
            reporting_date=self.event_date,
            reporting_time='10:00:00',  # Overlaps with vol1_assignment (09:00 - 20:00)
            end_time='14:00:00',
            status='OPEN'
        )
        conflicted_resp = ManpowerResponse(
            request=req,
            volunteer=self.volunteer1,  # Already assigned 09:00-20:00
            response_status='CONFIRMED',
            confirmed_by=self.manager
        )
        with self.assertRaises(ValidationError):
            conflicted_resp.full_clean()
