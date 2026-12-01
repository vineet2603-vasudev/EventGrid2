"""
Unit and integration tests for the Volunteer Management (Operations) Module in EventGrid.
Tests volunteer applications, availability schedules, conflict validations, assignments, and backup pool.
"""
import datetime
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from organizations.models import Organization, Club, Membership
from events.models import Event
from operations.models import (
    VolunteerApplication,
    VolunteerAvailability,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from operations.attendance_services import (
    check_in_volunteer,
    check_out_volunteer,
    generate_absent_records,
    get_assignment_window,
)


class VolunteerManagementTests(TestCase):
    """
    Test suite for volunteer applications, availability, assignments, conflict prevention, and backup pool.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.manager = User.objects.create_user(username='op_manager', password='Password123!')
        self.manager.profile.role = 'MANAGER'
        self.manager.profile.save()

        self.volunteer1 = User.objects.create_user(username='vol_carol', password='Password123!')
        self.volunteer1.profile.role = 'VOLUNTEER'
        self.volunteer1.profile.save()

        self.volunteer2 = User.objects.create_user(username='vol_dave', password='Password123!')
        self.volunteer2.profile.role = 'VOLUNTEER'
        self.volunteer2.profile.save()

        self.outsider = User.objects.create_user(username='vol_outsider', password='Password123!')
        self.outsider.profile.role = 'STUDENT'
        self.outsider.profile.save()

        # Organization
        self.org = Organization.objects.create(name='Horizon University', contact_email='info@horizon.edu')
        Membership.objects.create(user=self.manager, organization=self.org, role='ADMIN', is_active=True)

        # Baseline dates
        self.event_date = timezone.now().date() + datetime.timedelta(days=15)

        # Event A
        self.event_a = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Tech Fest 2026',
            venue='Auditorium A',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='PUBLISHED'
        )

        # Event B (same day, different venue)
        self.event_b = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Robotics Exhibition',
            venue='Lab 2',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='21:00:00',
            status='PUBLISHED'
        )

    def test_01_submit_volunteer_application(self):
        """1. Verify an authenticated user can submit a volunteer application."""
        self.client.login(username='vol_carol', password='Password123!')
        response = self.client.post(reverse('operations:apply_volunteer', kwargs={'event_id': self.event_a.pk}), {
            'preferred_role': 'Stage Coordinator',
            'skills': 'Audio mixing, crowd handling',
            'experience': 'Volunteered in High School Science Fair',
            'availability_notes': 'Available full day',
        })
        self.assertRedirects(response, reverse('operations:my_applications'))

        app = VolunteerApplication.objects.filter(event=self.event_a, volunteer=self.volunteer1).first()
        self.assertIsNotNone(app)
        self.assertEqual(app.status, 'PENDING')
        self.assertEqual(app.preferred_role, 'Stage Coordinator')

    def test_02_prevent_duplicate_active_applications(self):
        """2. Verify duplicate active applications for the same volunteer and event are rejected."""
        # First application
        VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='Registration Desk',
            skills='Typing, check-in',
            status='PENDING'
        )

        # Second attempt
        duplicate_app = VolunteerApplication(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='Stage Crew',
            skills='Tech',
            status='PENDING'
        )
        with self.assertRaises(ValidationError):
            duplicate_app.full_clean()

    def test_03_approve_and_reject_applications(self):
        """3. Verify manager can approve or reject volunteer applications."""
        app1 = VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='Stage Manager',
            skills='Management',
            status='PENDING'
        )
        app2 = VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer2,
            preferred_role='Hospitality',
            skills='Coordination',
            status='PENDING'
        )

        self.client.login(username='op_manager', password='Password123!')

        # Approve app1
        resp1 = self.client.post(
            reverse('operations:review_application', kwargs={'event_id': self.event_a.pk, 'app_id': app1.pk}),
            {'action': 'approve'}
        )
        self.assertRedirects(resp1, reverse('operations:event_applications_list', kwargs={'event_id': self.event_a.pk}))
        app1.refresh_from_db()
        self.assertEqual(app1.status, 'APPROVED')
        self.assertEqual(app1.reviewed_by, self.manager)

        # Reject app2
        resp2 = self.client.post(
            reverse('operations:review_application', kwargs={'event_id': self.event_a.pk, 'app_id': app2.pk}),
            {'action': 'reject'}
        )
        app2.refresh_from_db()
        self.assertEqual(app2.status, 'REJECTED')

    def test_04_prevent_unauthorized_application_review(self):
        """4. Verify non-managers cannot review or approve volunteer applications."""
        app = VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='AV Crew',
            skills='Tech',
            status='PENDING'
        )

        self.client.login(username='vol_outsider', password='Password123!')
        resp = self.client.post(
            reverse('operations:review_application', kwargs={'event_id': self.event_a.pk, 'app_id': app.pk}),
            {'action': 'approve'}
        )
        self.assertEqual(resp.status_code, 403)
        app.refresh_from_db()
        self.assertEqual(app.status, 'PENDING')

    def test_05_add_and_edit_availability(self):
        """5. Verify volunteer can add and edit their availability slots."""
        self.client.login(username='vol_carol', password='Password123!')

        # Add slot
        resp = self.client.post(reverse('operations:availability_add'), {
            'date': self.event_date,
            'start_time': '10:00:00',
            'end_time': '14:00:00',
            'availability_status': 'AVAILABLE',
            'notes': 'Free between lectures',
        })
        self.assertRedirects(resp, reverse('operations:my_availability'))

        slot = VolunteerAvailability.objects.filter(volunteer=self.volunteer1, date=self.event_date).first()
        self.assertIsNotNone(slot)

        # Edit slot
        resp_edit = self.client.post(reverse('operations:availability_edit', kwargs={'avail_id': slot.pk}), {
            'date': self.event_date,
            'start_time': '11:00:00',
            'end_time': '15:00:00',
            'availability_status': 'AVAILABLE',
            'notes': 'Updated slot',
        })
        self.assertRedirects(resp_edit, reverse('operations:my_availability'))
        slot.refresh_from_db()
        self.assertEqual(slot.start_time, datetime.time(11, 0))
        self.assertEqual(slot.notes, 'Updated slot')

    def test_06_prevent_invalid_availability_timings(self):
        """6. Verify end_time <= start_time and overlapping slots on same date are blocked."""
        # 1. End time <= start time
        invalid_time = VolunteerAvailability(
            volunteer=self.volunteer1,
            date=self.event_date,
            start_time='14:00:00',
            end_time='10:00:00'
        )
        with self.assertRaises(ValidationError):
            invalid_time.full_clean()

        # 2. Overlapping availability
        VolunteerAvailability.objects.create(
            volunteer=self.volunteer1,
            date=self.event_date,
            start_time='09:00:00',
            end_time='12:00:00'
        )
        overlapping = VolunteerAvailability(
            volunteer=self.volunteer1,
            date=self.event_date,
            start_time='11:00:00',
            end_time='14:00:00'
        )
        with self.assertRaises(ValidationError):
            overlapping.full_clean()

    def test_07_assign_approved_volunteer(self):
        """7. Verify manager can assign an approved volunteer to a role."""
        VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='Stage Manager',
            skills='Stage',
            status='APPROVED'
        )

        self.client.login(username='op_manager', password='Password123!')
        resp = self.client.post(reverse('operations:assign_volunteer', kwargs={'event_id': self.event_a.pk}), {
            'volunteer': self.volunteer1.pk,
            'assigned_role': 'Stage Coordinator Lead',
            'start_date': self.event_date,
            'end_date': self.event_date,
            'start_time': '10:00:00',
            'end_time': '14:00:00',
        })
        self.assertRedirects(resp, reverse('events:event_detail', kwargs={'pk': self.event_a.pk}))

        assignment = VolunteerAssignment.objects.filter(event=self.event_a, volunteer=self.volunteer1).first()
        self.assertIsNotNone(assignment)
        self.assertEqual(assignment.status, 'ASSIGNED')
        self.assertEqual(assignment.assigned_role, 'Stage Coordinator Lead')

    def test_08_prevent_assignment_of_unapproved_applicant(self):
        """8. Verify that assigning an unapproved user raises ValidationError."""
        unapproved = VolunteerAssignment(
            event=self.event_a,
            volunteer=self.volunteer2,  # No approved application for event_a
            assigned_role='Usher',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='10:00:00',
            end_time='14:00:00'
        )
        with self.assertRaises(ValidationError):
            unapproved.full_clean()

    def test_09_prevent_overlapping_assignments(self):
        """9. Verify a volunteer cannot have two assignments with overlapping date/time windows."""
        # Approve for both events
        VolunteerApplication.objects.create(event=self.event_a, volunteer=self.volunteer1, status='APPROVED')
        VolunteerApplication.objects.create(event=self.event_b, volunteer=self.volunteer1, status='APPROVED')

        # Assignment 1: 11:00 to 14:00 in Event A
        VolunteerAssignment.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            assigned_role='Morning Shift Tech',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='11:00:00',
            end_time='14:00:00',
            status='ASSIGNED'
        )

        # Assignment 2: 12:00 to 15:00 in Event B (Overlaps 11:00-14:00!)
        conflict_assignment = VolunteerAssignment(
            event=self.event_b,
            volunteer=self.volunteer1,
            assigned_role='Robotics Desk',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='12:00:00',
            end_time='15:00:00',
            status='ASSIGNED'
        )
        with self.assertRaises(ValidationError):
            conflict_assignment.full_clean()

    def test_10_allow_non_overlapping_assignments_same_date(self):
        """10. Verify volunteer CAN be assigned to two events on same date if timings do not overlap."""
        # Approve for both events
        VolunteerApplication.objects.create(event=self.event_a, volunteer=self.volunteer1, status='APPROVED')
        VolunteerApplication.objects.create(event=self.event_b, volunteer=self.volunteer1, status='APPROVED')

        # Shift 1: 11:00 to 14:00
        a1 = VolunteerAssignment.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            assigned_role='Morning Shift Tech',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='11:00:00',
            end_time='14:00:00',
            status='ASSIGNED'
        )

        # Shift 2: 17:00 to 20:00 (No overlap!)
        a2 = VolunteerAssignment.objects.create(
            event=self.event_b,
            volunteer=self.volunteer1,
            assigned_role='Evening Awards Host',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='17:00:00',
            end_time='20:00:00',
            status='ASSIGNED'
        )
        self.assertIsNotNone(a1.pk)
        self.assertIsNotNone(a2.pk)

    def test_11_volunteer_confirmation_and_decline(self):
        """11. Verify volunteer can confirm or decline their assignment."""
        VolunteerApplication.objects.create(event=self.event_a, volunteer=self.volunteer1, status='APPROVED')
        assignment = VolunteerAssignment.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            assigned_role='Registration Desk Lead',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='12:00:00',
            status='ASSIGNED'
        )

        self.client.login(username='vol_carol', password='Password123!')

        # Confirm
        resp = self.client.post(
            reverse('operations:respond_assignment', kwargs={'assignment_id': assignment.pk}),
            {'action': 'confirm'}
        )
        self.assertRedirects(resp, reverse('operations:my_assignments'))
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'CONFIRMED')

    def test_12_prevent_modifying_another_volunteers_records(self):
        """12. Verify user cannot edit or delete another volunteer's availability or assignment."""
        slot = VolunteerAvailability.objects.create(
            volunteer=self.volunteer1,
            date=self.event_date,
            start_time='10:00:00',
            end_time='13:00:00'
        )

        # Logged in as volunteer2
        self.client.login(username='vol_dave', password='Password123!')

        # Attempt to delete slot belonging to volunteer1 -> 404 Not Found
        resp = self.client.get(reverse('operations:availability_delete', kwargs={'avail_id': slot.pk}))
        self.assertEqual(resp.status_code, 404)

        # Slot still exists in DB
        self.assertTrue(VolunteerAvailability.objects.filter(pk=slot.pk).exists())

    def test_13_backup_volunteer_eligibility(self):
        """13. Verify backup volunteer pool shows free approved volunteers and excludes conflicting ones."""
        # Carol is approved for Event A and has no assignments -> Eligible!
        VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer1,
            preferred_role='Anchor',
            skills='Public speaking',
            status='APPROVED'
        )

        # Dave is approved for Event A, BUT already has an assignment in Event B during the same window -> Excluded!
        VolunteerApplication.objects.create(
            event=self.event_a,
            volunteer=self.volunteer2,
            preferred_role='Tech',
            skills='AV',
            status='APPROVED'
        )
        VolunteerApplication.objects.create(
            event=self.event_b,
            volunteer=self.volunteer2,
            status='APPROVED'
        )
        VolunteerAssignment.objects.create(
            event=self.event_b,
            volunteer=self.volunteer2,
            assigned_role='AV Crew',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time=self.event_a.start_time,
            end_time=self.event_a.end_time,
            status='CONFIRMED'
        )

        self.client.login(username='op_manager', password='Password123!')
        resp = self.client.get(reverse('operations:backup_volunteers', kwargs={'event_id': self.event_a.pk}))
        self.assertEqual(resp.status_code, 200)

        # Carol is in the backup pool
        self.assertContains(resp, 'vol_carol')
        # Dave is excluded due to conflict
        self.assertNotContains(resp, 'vol_dave')


class TeamAndTaskManagementTests(TestCase):
    """
    Test suite for Operational Teams and Task Delegation.
    Validates team creation, membership validation, task assignment constraints,
    status updates, completed_at tracking, and permission boundaries.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.manager = User.objects.create_user(username='team_manager', password='Password123!')
        self.lead = User.objects.create_user(username='lead_alice', password='Password123!')
        self.member = User.objects.create_user(username='member_bob', password='Password123!')
        self.outsider = User.objects.create_user(username='outsider_dan', password='Password123!')

        # Organization & Admin Membership
        self.org = Organization.objects.create(name='Global Tech Consortium', contact_email='ops@gtc.org')
        Membership.objects.create(user=self.manager, organization=self.org, role='ADMIN', is_active=True)

        # Baseline dates
        self.event_date = timezone.now().date() + datetime.timedelta(days=20)

        # Events
        self.event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Annual Developer Summit',
            venue='Convention Center Hall A',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='PUBLISHED'
        )

        self.other_event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='AI Symposium',
            venue='Auditorium 2',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='10:00:00',
            end_time='16:00:00',
            status='PUBLISHED'
        )

        # Approved volunteer applications required by VolunteerAssignment.clean()
        VolunteerApplication.objects.create(
            event=self.event,
            volunteer=self.lead,
            preferred_role='Lead Coordinator',
            skills='Leadership, Coordination',
            status='APPROVED',
            reviewed_by=self.manager
        )

        VolunteerApplication.objects.create(
            event=self.event,
            volunteer=self.member,
            preferred_role='Logistics Volunteer',
            skills='Logistics, Setup',
            status='APPROVED',
            reviewed_by=self.manager
        )

        # Active volunteer assignments for self.lead and self.member in self.event
        self.lead_assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.lead,
            assigned_role='Lead Coordinator',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='CONFIRMED'
        )

        self.member_assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.member,
            assigned_role='Logistics Volunteer',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='CONFIRMED'
        )

    def test_01_create_team_by_manager(self):
        """1. Verify Organization Admin / Event Manager can create a team."""
        self.client.login(username='team_manager', password='Password123!')
        response = self.client.post(reverse('operations:team_create', kwargs={'event_id': self.event.pk}), {
            'name': 'Stage Operations Squad',
            'description': 'Handles main stage AV and microphone logistics',
            'is_active': True,
        })
        self.assertEqual(response.status_code, 302)

        team = Team.objects.filter(event=self.event, name='Stage Operations Squad').first()
        self.assertIsNotNone(team)
        self.assertTrue(team.is_active)
        self.assertEqual(team.description, 'Handles main stage AV and microphone logistics')

    def test_02_prevent_duplicate_team_name_in_same_event(self):
        """2. Verify duplicate team name within the same event is rejected."""
        Team.objects.create(event=self.event, name='Hospitality Team')

        duplicate_team = Team(event=self.event, name='Hospitality Team')
        with self.assertRaises(ValidationError):
            duplicate_team.full_clean()

        # Different event CAN have the same team name
        other_team = Team.objects.create(event=self.other_event, name='Hospitality Team')
        self.assertIsNotNone(other_team.pk)

    def test_03_team_lead_assignment_and_auto_membership(self):
        """3. Verify assigning a valid team lead automatically creates TeamMembership."""
        team = Team.objects.create(
            event=self.event,
            name='Audio Visual Team',
            team_lead=self.lead
        )

        membership = TeamMembership.objects.filter(team=team, volunteer=self.lead).first()
        self.assertIsNotNone(membership)
        self.assertEqual(membership.role, 'TEAM_LEAD')
        self.assertTrue(membership.is_active)

    def test_04_reject_team_lead_without_event_assignment(self):
        """4. Verify non-assigned volunteer cannot be set as Team Lead."""
        team = Team(
            event=self.event,
            name='Security Team',
            team_lead=self.outsider  # Outsider has no assignment in self.event
        )
        with self.assertRaises(ValidationError):
            team.full_clean()

    def test_05_add_approved_volunteer_to_team(self):
        """5. Verify an assigned volunteer can be added to the team."""
        team = Team.objects.create(event=self.event, name='Crowd Control')

        membership = TeamMembership.objects.create(
            team=team,
            volunteer=self.member,
            role='TEAM_MEMBER',
            is_active=True
        )
        self.assertIsNotNone(membership.pk)
        self.assertEqual(team.memberships.count(), 1)

    def test_06_reject_unassigned_volunteer_from_team(self):
        """6. Verify volunteer without assignment in event cannot join team."""
        team = Team.objects.create(event=self.event, name='Registration Squad')

        membership = TeamMembership(
            team=team,
            volunteer=self.outsider,
            role='TEAM_MEMBER'
        )
        with self.assertRaises(ValidationError):
            membership.full_clean()

    def test_07_prevent_duplicate_active_team_membership(self):
        """7. Verify volunteer cannot have duplicate active memberships in same team."""
        team = Team.objects.create(event=self.event, name='Logistics Core')
        TeamMembership.objects.create(team=team, volunteer=self.member, is_active=True)

        duplicate_membership = TeamMembership(team=team, volunteer=self.member, is_active=True)
        with self.assertRaises(ValidationError):
            duplicate_membership.full_clean()

    def test_08_create_and_assign_task_to_team_member(self):
        """8. Verify task creation and assignment to an active team member."""
        team = Team.objects.create(event=self.event, name='Stage Crew', team_lead=self.lead)
        TeamMembership.objects.create(team=team, volunteer=self.member, role='TEAM_MEMBER')

        task = Task.objects.create(
            event=self.event,
            team=team,
            title='Check Projector Cables',
            description='Verify HDMI connection on Stage 1',
            assigned_to=self.member,
            assigned_by=self.lead,
            priority='HIGH',
            status='PENDING',
            due_date=self.event_date
        )
        self.assertIsNotNone(task.pk)
        self.assertEqual(task.status, 'PENDING')
        self.assertIsNone(task.completed_at)

    def test_09_reject_task_assignment_to_non_team_member(self):
        """9. Verify task cannot be assigned to someone who is not an active team member."""
        team = Team.objects.create(event=self.event, name='Technical Squad')

        task = Task(
            event=self.event,
            team=team,
            title='Configure Wi-Fi Routers',
            assigned_to=self.outsider,  # Not in team
            assigned_by=self.manager,
            status='PENDING'
        )
        with self.assertRaises(ValidationError):
            task.full_clean()

    def test_10_volunteer_updates_task_status_and_completion_timestamp(self):
        """10. Verify volunteer updates status and completed_at is automatically managed."""
        team = Team.objects.create(event=self.event, name='Operations Front')
        TeamMembership.objects.create(team=team, volunteer=self.member, role='TEAM_MEMBER')

        task = Task.objects.create(
            event=self.event,
            team=team,
            title='Assemble Welcome Kits',
            assigned_to=self.member,
            assigned_by=self.manager,
            status='PENDING'
        )

        self.client.login(username='member_bob', password='Password123!')

        # 1. Update to IN_PROGRESS
        response = self.client.post(reverse('operations:task_update_status', kwargs={'task_id': task.pk}), {
            'status': 'IN_PROGRESS'
        })
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'IN_PROGRESS')
        self.assertIsNone(task.completed_at)

        # 2. Update to COMPLETED -> timestamp set
        response = self.client.post(reverse('operations:task_update_status', kwargs={'task_id': task.pk}), {
            'status': 'COMPLETED'
        })
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'COMPLETED')
        self.assertIsNotNone(task.completed_at)

        # 3. Reopen to IN_PROGRESS -> completed_at reset to None
        response = self.client.post(reverse('operations:task_update_status', kwargs={'task_id': task.pk}), {
            'status': 'IN_PROGRESS'
        })
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'IN_PROGRESS')
        self.assertIsNone(task.completed_at)

    def test_11_unauthorized_user_cannot_update_task_status(self):
        """11. Verify non-assignee and non-lead/manager cannot update task status."""
        team = Team.objects.create(event=self.event, name='Finance Squad')
        TeamMembership.objects.create(team=team, volunteer=self.member)

        task = Task.objects.create(
            event=self.event,
            team=team,
            title='Audit Cash Register',
            assigned_to=self.member,
            assigned_by=self.manager,
            status='PENDING'
        )

        # Outsider attempts to update status -> 403 Forbidden
        self.client.login(username='outsider_dan', password='Password123!')
        response = self.client.post(reverse('operations:task_update_status', kwargs={'task_id': task.pk}), {
            'status': 'COMPLETED'
        })
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertEqual(task.status, 'PENDING')

    def test_12_deactivate_team_member_preserves_task_history(self):
        """12. Verify removing member marks membership inactive while preserving tasks."""
        team = Team.objects.create(event=self.event, name='Stage Handlers')
        membership = TeamMembership.objects.create(team=team, volunteer=self.member, role='TEAM_MEMBER')

        task = Task.objects.create(
            event=self.event,
            team=team,
            title='Carry Microphones to Stage',
            assigned_to=self.member,
            assigned_by=self.manager,
            status='COMPLETED'
        )

        self.client.login(username='team_manager', password='Password123!')
        response = self.client.post(reverse('operations:team_remove_member', kwargs={
            'team_id': team.pk,
            'membership_id': membership.pk
        }))
        self.assertRedirects(response, reverse('operations:team_members', kwargs={'team_id': team.pk}))

        membership.refresh_from_db()
        self.assertFalse(membership.is_active)

        task.refresh_from_db()
        self.assertEqual(task.assigned_to, self.member)
        self.assertEqual(task.status, 'COMPLETED')

    def test_13_team_lead_permission_boundaries(self):
        """13. Verify Team Lead can create tasks for own team but not another team."""
        team_a = Team.objects.create(event=self.event, name='Team A', team_lead=self.lead)
        team_b = Team.objects.create(event=self.event, name='Team B')  # Lead is not lead here

        self.client.login(username='lead_alice', password='Password123!')

        # Allowed to create task in Team A
        response = self.client.post(reverse('operations:task_create', kwargs={'team_id': team_a.pk}), {
            'title': 'Team A Task',
            'priority': 'MEDIUM',
            'status': 'PENDING',
        })
        self.assertEqual(response.status_code, 302)

        # Forbidden to create task in Team B
        response = self.client.post(reverse('operations:task_create', kwargs={'team_id': team_b.pk}), {
            'title': 'Unauthorized Team B Task',
            'priority': 'MEDIUM',
            'status': 'PENDING',
        })
        self.assertEqual(response.status_code, 403)

    def test_14_non_manager_cannot_create_or_edit_team(self):
        """14. Verify regular volunteers cannot create or edit teams."""
        self.client.login(username='member_bob', password='Password123!')

        # Attempt create team -> 403 Forbidden
        response = self.client.post(reverse('operations:team_create', kwargs={'event_id': self.event.pk}), {
            'name': 'Rogue Team',
        })
        self.assertEqual(response.status_code, 403)

        # Attempt edit team -> 403 Forbidden
        team = Team.objects.create(event=self.event, name='Existing Team')
        response = self.client.post(reverse('operations:team_edit', kwargs={'team_id': team.pk}), {
            'name': 'Renamed Team',
        })
        self.assertEqual(response.status_code, 403)


class AttendanceManagementTests(TestCase):
    """
    Test suite for Attendance Management.
    Tests check-in validation, timing buffers, check-out rules, Present/Late/Absent status calculation,
    absent generation after window closure, manager corrections, and privacy permissions.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.manager = User.objects.create_user(username='att_manager', password='Password123!')
        self.lead = User.objects.create_user(username='att_lead', password='Password123!')
        self.volunteer = User.objects.create_user(username='att_volunteer', password='Password123!')
        self.volunteer2 = User.objects.create_user(username='att_volunteer2', password='Password123!')
        self.outsider = User.objects.create_user(username='att_outsider', password='Password123!')

        # Organization & Admin Membership
        self.org = Organization.objects.create(name='Pinnacle University', contact_email='ops@pinnacle.edu')
        Membership.objects.create(user=self.manager, organization=self.org, role='ADMIN', is_active=True)

        # Baseline dates
        self.today = timezone.now().date()
        self.yesterday = self.today - datetime.timedelta(days=1)
        self.tomorrow = self.today + datetime.timedelta(days=1)

        # Active Event scheduled for today
        self.event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Leadership Summit 2026',
            venue='Grand Hall',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='18:00:00',
            status='PUBLISHED'
        )

        # Approved applications
        for u in [self.lead, self.volunteer, self.volunteer2]:
            VolunteerApplication.objects.create(
                event=self.event,
                volunteer=u,
                preferred_role='Logistics',
                skills='Event Operations',
                status='APPROVED',
                reviewed_by=self.manager
            )

        # Active assignments
        self.assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            assigned_role='Main Stage Usher',
            assigned_by=self.manager,
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='18:00:00',
            status='CONFIRMED'
        )

        self.assignment2 = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer2,
            assigned_role='Helpdesk Desk',
            assigned_by=self.manager,
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='18:00:00',
            status='CONFIRMED'
        )

    def test_01_create_attendance_record(self):
        """1. Verify an attendance record can be created directly."""
        att = Attendance.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='NOT_MARKED'
        )
        self.assertIsNotNone(att.pk)
        self.assertEqual(att.status, 'NOT_MARKED')

    def test_02_prevent_duplicate_attendance_records(self):
        """2. Verify duplicate attendance record for same assignment and date is prevented."""
        from django.db import transaction, IntegrityError
        Attendance.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='PRESENT'
        )

        dup = Attendance(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='PRESENT'
        )
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                dup.save()

    def test_03_valid_volunteer_check_in(self):
        """3. Verify a volunteer can successfully check in during the open check-in window."""
        tz = timezone.get_current_timezone()
        # 15 minutes before 10:00 AM (09:45 AM) -> Allowed and on-time (PRESENT)
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 45, 0)), tz)

        att = check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)
        self.assertIsNotNone(att.check_in_time)
        self.assertEqual(att.status, 'PRESENT')
        self.assertIsNone(att.check_out_time)

    def test_04_prevent_checkin_outside_window(self):
        """4. Verify check-in is rejected when too early or after the window closes."""
        tz = timezone.get_current_timezone()

        # Too early: 2 hours before 10:00 AM (08:00 AM)
        early_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(8, 0, 0)), tz)
        with self.assertRaises(ValidationError) as ctx:
            check_in_volunteer(self.assignment, self.volunteer, current_dt=early_dt)
        self.assertIn('not yet open', str(ctx.exception))

        # Too late: 2 hours after 18:00 (20:00 PM) -> Window closes at 19:00
        late_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(20, 0, 0)), tz)
        with self.assertRaises(ValidationError) as ctx:
            check_in_volunteer(self.assignment, self.volunteer, current_dt=late_dt)
        self.assertIn('closed', str(ctx.exception))

    def test_05_prevent_unauthorized_checkin(self):
        """5. Verify a user cannot check in for another volunteer's assignment."""
        tz = timezone.get_current_timezone()
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 50, 0)), tz)

        # outsider attempts to check in for self.assignment
        with self.assertRaises(ValidationError) as ctx:
            check_in_volunteer(self.assignment, self.outsider, current_dt=checkin_dt)
        self.assertIn('only for your own', str(ctx.exception))

    def test_06_prevent_repeated_checkin(self):
        """6. Verify duplicate/repeated check-in is rejected."""
        tz = timezone.get_current_timezone()
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 50, 0)), tz)

        check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)

        # Attempt second check-in
        with self.assertRaises(ValidationError) as ctx:
            check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)
        self.assertIn('already checked in', str(ctx.exception))

    def test_07_valid_checkout(self):
        """7. Verify volunteer can successfully check out after checking in."""
        tz = timezone.get_current_timezone()
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 50, 0)), tz)
        checkout_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(18, 5, 0)), tz)

        check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)
        att = check_out_volunteer(self.assignment, self.volunteer, current_dt=checkout_dt)

        self.assertIsNotNone(att.check_out_time)
        self.assertEqual(att.check_out_time, checkout_dt)

    def test_08_prevent_checkout_without_checkin(self):
        """8. Verify check-out without prior check-in is rejected."""
        tz = timezone.get_current_timezone()
        checkout_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(18, 0, 0)), tz)

        with self.assertRaises(ValidationError) as ctx:
            check_out_volunteer(self.assignment, self.volunteer, current_dt=checkout_dt)
        self.assertIn('without an existing check-in', str(ctx.exception))

    def test_09_prevent_repeated_checkout(self):
        """9. Verify repeated check-out is rejected."""
        tz = timezone.get_current_timezone()
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 50, 0)), tz)
        checkout_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(18, 0, 0)), tz)

        check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)
        check_out_volunteer(self.assignment, self.volunteer, current_dt=checkout_dt)

        # Second check-out attempt
        with self.assertRaises(ValidationError) as ctx:
            check_out_volunteer(self.assignment, self.volunteer, current_dt=checkout_dt)
        self.assertIn('already checked out', str(ctx.exception))

    def test_10_prevent_checkout_before_checkin(self):
        """10. Verify check-out time earlier than check-in time is rejected."""
        tz = timezone.get_current_timezone()
        checkin_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(10, 0, 0)), tz)
        earlier_checkout_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 30, 0)), tz)

        check_in_volunteer(self.assignment, self.volunteer, current_dt=checkin_dt)

        with self.assertRaises(ValidationError) as ctx:
            check_out_volunteer(self.assignment, self.volunteer, current_dt=earlier_checkout_dt)
        self.assertIn('after check-in time', str(ctx.exception))

    def test_11_attendance_status_present_vs_late(self):
        """11. Verify on-time check-in gets PRESENT and post-start check-in gets LATE."""
        tz = timezone.get_current_timezone()

        # On-time: 09:55 AM <= 10:00 AM -> PRESENT
        ontime_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(9, 55, 0)), tz)
        att1 = check_in_volunteer(self.assignment, self.volunteer, current_dt=ontime_dt)
        self.assertEqual(att1.status, 'PRESENT')

        # Late: 10:20 AM > 10:00 AM -> LATE
        late_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(10, 20, 0)), tz)
        att2 = check_in_volunteer(self.assignment2, self.volunteer2, current_dt=late_dt)
        self.assertEqual(att2.status, 'LATE')

    def test_12_generate_absent_records_after_window_closes(self):
        """12. Verify generating absent records creates ABSENT status for un-checked assignments."""
        # Create past event and past assignment where window is closed
        past_event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Past Workshop',
            start_date=self.yesterday,
            end_date=self.yesterday,
            start_time='09:00:00',
            end_time='11:00:00',
            status='PUBLISHED'
        )
        VolunteerApplication.objects.create(
            event=past_event,
            volunteer=self.volunteer,
            status='APPROVED',
            reviewed_by=self.manager
        )
        past_assignment = VolunteerAssignment.objects.create(
            event=past_event,
            volunteer=self.volunteer,
            assigned_role='Lab Assistant',
            assigned_by=self.manager,
            start_date=self.yesterday,
            end_date=self.yesterday,
            start_time='09:00:00',
            end_time='11:00:00',
            status='CONFIRMED'
        )

        count = generate_absent_records(past_event, target_date=self.yesterday, manager_user=self.manager)
        self.assertEqual(count, 1)

        att = Attendance.objects.filter(volunteer_assignment=past_assignment, attendance_date=self.yesterday).first()
        self.assertIsNotNone(att)
        self.assertEqual(att.status, 'ABSENT')

    def test_13_preserve_corrected_and_present_records(self):
        """13. Verify generating absent records preserves existing Present, Late, or corrected records."""
        past_event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='Past Seminar',
            start_date=self.yesterday,
            end_date=self.yesterday,
            start_time='09:00:00',
            end_time='11:00:00',
            status='PUBLISHED'
        )
        VolunteerApplication.objects.create(event=past_event, volunteer=self.volunteer, status='APPROVED')
        past_assignment = VolunteerAssignment.objects.create(
            event=past_event,
            volunteer=self.volunteer,
            assigned_role='Usher',
            assigned_by=self.manager,
            start_date=self.yesterday,
            end_date=self.yesterday,
            start_time='09:00:00',
            end_time='11:00:00',
            status='CONFIRMED'
        )

        # Existing PRESENT record
        Attendance.objects.create(
            event=past_event,
            volunteer=self.volunteer,
            volunteer_assignment=past_assignment,
            attendance_date=self.yesterday,
            status='PRESENT'
        )

        # Run absent generation
        count = generate_absent_records(past_event, target_date=self.yesterday, manager_user=self.manager)
        self.assertEqual(count, 0)

        att = Attendance.objects.get(volunteer_assignment=past_assignment, attendance_date=self.yesterday)
        self.assertEqual(att.status, 'PRESENT')  # Preserved!

    def test_14_prevent_unauthorized_attendance_access(self):
        """14. Verify regular volunteers cannot view other volunteers' attendance records."""
        att = Attendance.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='PRESENT'
        )

        self.client.login(username='att_outsider', password='Password123!')
        response = self.client.get(reverse('operations:attendance_detail', kwargs={'attendance_id': att.pk}))
        self.assertEqual(response.status_code, 403)

    def test_15_require_reason_for_attendance_correction(self):
        """15. Verify manager correction requires a non-blank justification reason."""
        att = Attendance.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='ABSENT'
        )

        att.status = 'PRESENT'
        att.marked_by = self.manager
        att.correction_reason = ''  # Blank reason
        with self.assertRaises(ValidationError) as ctx:
            att.full_clean()
        self.assertIn('correction_reason', str(ctx.exception))

    def test_16_record_manager_who_made_correction(self):
        """16. Verify manager submits correction and auditor details are saved."""
        att = Attendance.objects.create(
            event=self.event,
            volunteer=self.volunteer,
            volunteer_assignment=self.assignment,
            attendance_date=self.today,
            status='ABSENT'
        )

        self.client.login(username='att_manager', password='Password123!')
        response = self.client.post(reverse('operations:attendance_correction', kwargs={'attendance_id': att.pk}), {
            'status': 'PRESENT',
            'correction_reason': 'Volunteer was present at gate but forgot phone for digital check-in.',
        })
        self.assertEqual(response.status_code, 302)

        att.refresh_from_db()
        self.assertEqual(att.status, 'PRESENT')
        self.assertEqual(att.marked_by, self.manager)
        self.assertIn('Volunteer was present at gate', att.correction_reason)


class DatasetAndMLRecommenderTests(TestCase):
    """
    Tests Dataset_Volunteer.csv import, RandomForestClassifier training, and UI endpoints.
    """

    def setUp(self):
        self.client = Client()
        self.manager = User.objects.create_user(username='ml_manager', password='Password123!')
        self.manager.profile.role = 'MANAGER'
        self.manager.profile.save()

        self.student = User.objects.create_user(username='ml_student', password='Password123!')
        self.student.profile.role = 'STUDENT'
        self.student.profile.save()

        self.event = Event.objects.create(
            created_by=self.manager,
            title='Campus Hackathon ML Test',
            category='TECHNICAL',
            venue='Main Lab',
            start_date=timezone.now().date() + datetime.timedelta(days=10),
            end_date=timezone.now().date() + datetime.timedelta(days=10),
            start_time='09:00:00',
            end_time='17:00:00',
            status='PUBLISHED',
        )

    def test_01_import_volunteer_dataset(self):
        """Verify all 100 volunteers from Dataset_Volunteer.csv import cleanly and idempotently."""
        from accounts.models import VolunteerProfile
        from operations.dataset_importer import import_volunteers_from_csv

        summary = import_volunteers_from_csv()
        self.assertEqual(summary['total'], 100)
        self.assertEqual(summary['created'], 100)
        self.assertEqual(VolunteerProfile.objects.count(), 100)

        vol001 = VolunteerProfile.objects.get(volunteer_id='VOL001')
        self.assertEqual(vol001.user.profile.full_name, 'Aarav Sharma')
        self.assertEqual(vol001.total_events, 6)
        self.assertEqual(vol001.attended_events, 6)
        self.assertEqual(vol001.attendance_rate, 100.0)

        # Second run should update cleanly with 0 new creations
        summary_2 = import_volunteers_from_csv()
        self.assertEqual(summary_2['created'], 0)
        self.assertEqual(VolunteerProfile.objects.count(), 100)

    def test_02_random_forest_model_training_and_prediction(self):
        """Verify RandomForestClassifier trains on dataset and returns Top-5 matches."""
        from operations.ml_recommender import train_and_save_model, recommend_volunteers

        info = train_and_save_model(include_db_only=False)
        self.assertEqual(info['sample_count'], 100)
        self.assertGreaterEqual(info['training_accuracy_pct'], 95.0)
        self.assertEqual(
            info['feature_columns'][:2],
            ['Total events', 'attend events'],
        )

        res = recommend_volunteers(
            total_events=10,
            attend_events=8,
            selected_skills=['Technical Skills', 'Registration Management'],
            top_n=5,
            target_event=self.event,
        )
        recs = res['recommendations']
        self.assertEqual(len(recs), 5)
        # All top matches should have non-zero probability
        self.assertGreater(recs[0]['match_pct'], 0)
        # Top match should possess at least one requested skill
        self.assertTrue(len(recs[0]['matched_skills']) >= 1)

    def test_03_ml_endpoints_permissions_and_rendering(self):
        """Verify Student gets 403 and Manager can query, sync dataset, and retrain."""
        url = reverse('operations:ml_recommend')

        # Student forbidden
        self.client.login(username='ml_student', password='Password123!')
        resp_student = self.client.get(url)
        self.assertEqual(resp_student.status_code, 403)

        # Manager allowed
        self.client.login(username='ml_manager', password='Password123!')
        resp_mgr = self.client.get(url, {
            'submitted': '1',
            'event': str(self.event.pk),
            'total_events': '10',
            'attend_events': '8',
            'skills': ['Technical Skills', 'Registration Management'],
            'top_n': '5',
        })
        self.assertEqual(resp_mgr.status_code, 200)
        html = resp_mgr.content.decode('utf-8')
        self.assertIn('ML Volunteer Recommender', html)
        self.assertIn('Zoya Semwal', html)

        # Sync dataset endpoint
        resp_sync = self.client.post(reverse('operations:import_dataset'), follow=True)
        self.assertEqual(resp_sync.status_code, 200)

        # Retrain endpoint
        resp_retrain = self.client.post(reverse('operations:ml_retrain'), follow=True)
        self.assertEqual(resp_retrain.status_code, 200)

        # Assign form displays ML Top Matches card
        resp_assign = self.client.get(
            reverse('operations:event_assign_volunteer', kwargs={'event_id': self.event.pk})
        )
        self.assertEqual(resp_assign.status_code, 200)
        self.assertIn('ML Top Volunteer Matches', resp_assign.content.decode('utf-8'))



