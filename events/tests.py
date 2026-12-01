"""
Unit and integration tests for the Event Management Module in EventGrid.
Tests event creation, editing, parent/sub-event relationships, validation, permissions, and registrations.
"""
import datetime
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from organizations.models import Organization, Department, Club, Membership
from events.models import Event, EventRegistration


class EventManagementTests(TestCase):
    """
    Test suite for event lifecycle, sub-events, permissions, validation, and registration.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.admin_user = User.objects.create_user(username='festadmin', password='Password123!')
        self.admin_user.profile.role = 'ADMIN'
        self.admin_user.profile.save()

        self.club_manager = User.objects.create_user(username='clubmgr', password='Password123!')
        self.club_manager.profile.role = 'MANAGER'
        self.club_manager.profile.save()

        self.volunteer = User.objects.create_user(username='volunteer_joe', password='Password123!')
        self.volunteer.profile.role = 'VOLUNTEER'
        self.volunteer.profile.save()

        self.participant = User.objects.create_user(username='student_alice', password='Password123!')
        self.participant.profile.role = 'STUDENT'
        self.participant.profile.save()

        self.other_user = User.objects.create_user(username='other_bob', password='Password123!')
        self.other_user.profile.role = 'STUDENT'
        self.other_user.profile.save()

        # Organization
        self.org = Organization.objects.create(
            name='ABC College of Engineering',
            contact_email='fest@abc.edu'
        )

        # Department & Clubs
        self.dept_cse = Department.objects.create(organization=self.org, name='Computer Science')
        self.club_sac = Club.objects.create(organization=self.org, name='SAC', club_type='CENTRAL')
        self.club_mech = Club.objects.create(
            organization=self.org,
            name='Mechanical Club',
            club_type='DEPARTMENTAL'
        )

        # Memberships
        Membership.objects.create(user=self.admin_user, organization=self.org, role='ADMIN', is_active=True)
        Membership.objects.create(
            user=self.club_manager,
            organization=self.org,
            club=self.club_mech,
            role='MANAGER',
            is_active=True
        )
        Membership.objects.create(
            user=self.volunteer,
            organization=self.org,
            role='VOLUNTEER',
            is_active=True
        )

        # Baseline dates
        self.today = timezone.now().date() + datetime.timedelta(days=10)
        self.tomorrow = self.today + datetime.timedelta(days=2)

    def test_01_create_event(self):
        """1. Verify Organization Admin can create an event."""
        self.client.login(username='festadmin', password='Password123!')
        response = self.client.post(reverse('events:event_create'), {
            'organization': self.org.pk,
            'title': 'Hackathon 2026',
            'category': 'TECHNICAL',
            'venue': 'Computing Center Lab 3',
            'start_date': self.today,
            'end_date': self.tomorrow,
            'start_time': '09:00:00',
            'end_time': '18:00:00',
            'registration_required': True,
            'visibility': 'PUBLIC',
            'status': 'DRAFT',
        })
        event = Event.objects.filter(title='Hackathon 2026').first()
        self.assertIsNotNone(event)
        self.assertRedirects(response, reverse('events:event_detail', kwargs={'pk': event.pk}))
        self.assertEqual(event.created_by, self.admin_user)

    def test_02_edit_event(self):
        """2. Verify manager can edit an event."""
        event = Event.objects.create(
            organization=self.org,
            organizer_club=self.club_mech,
            created_by=self.club_manager,
            title='Old Robo War Title',
            venue='Ground Floor Hall',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='16:00:00',
            status='DRAFT'
        )

        self.client.login(username='clubmgr', password='Password123!')
        response = self.client.post(reverse('events:event_edit', kwargs={'pk': event.pk}), {
            'organization': self.org.pk,
            'organizer_club': self.club_mech.pk,
            'title': 'Robo War Arena 2026',
            'category': 'TECHNICAL',
            'venue': 'Main Indoor Sports Hall',
            'start_date': self.today,
            'end_date': self.today,
            'start_time': '10:00:00',
            'end_time': '16:00:00',
            'visibility': 'PUBLIC',
            'status': 'DRAFT',
        })
        self.assertRedirects(response, reverse('events:event_detail', kwargs={'pk': event.pk}))
        event.refresh_from_db()
        self.assertEqual(event.title, 'Robo War Arena 2026')
        self.assertEqual(event.venue, 'Main Indoor Sports Hall')

    def test_03_publish_and_cancel_event(self):
        """3. Verify publishing and cancelling event lifecycle."""
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Spring Cultural Festival',
            venue='Campus Grounds',
            start_date=self.today,
            end_date=self.tomorrow,
            start_time='10:00:00',
            end_time='20:00:00',
            status='DRAFT'
        )

        self.client.login(username='festadmin', password='Password123!')

        # Publish
        pub_response = self.client.get(reverse('events:event_publish', kwargs={'pk': event.pk}))
        self.assertRedirects(pub_response, reverse('events:event_detail', kwargs={'pk': event.pk}))
        event.refresh_from_db()
        self.assertEqual(event.status, 'PUBLISHED')

        # Cancel
        can_response = self.client.get(reverse('events:event_cancel', kwargs={'pk': event.pk}))
        self.assertRedirects(can_response, reverse('events:event_detail', kwargs={'pk': event.pk}))
        event.refresh_from_db()
        self.assertEqual(event.status, 'CANCELLED')

    def test_04_create_parent_and_sub_events(self):
        """4. Verify creating a parent festival (FIESTA) with sub-events (Robo War)."""
        # Parent festival
        fiesta = Event.objects.create(
            organization=self.org,
            organizer_club=self.club_sac,
            created_by=self.admin_user,
            title='FIESTA 2026',
            category='CULTURAL',
            venue='Main Auditorium',
            start_date=self.today,
            end_date=self.tomorrow,
            start_time='09:00:00',
            end_time='21:00:00',
            status='PUBLISHED'
        )

        # Sub-event
        robo_war = Event.objects.create(
            organization=self.org,
            organizer_club=self.club_mech,
            parent_event=fiesta,
            created_by=self.club_manager,
            title='Robo War',
            category='TECHNICAL',
            venue='Mechanical Workshop Quad',
            start_date=self.today,
            end_date=self.today,
            start_time='14:00:00',
            end_time='17:00:00',
            status='PUBLISHED'
        )

        self.assertEqual(robo_war.parent_event, fiesta)
        self.assertIn(robo_war, fiesta.sub_events.all())

        # Detail view of parent festival displays sub-event
        response = self.client.get(reverse('events:event_detail', kwargs={'pk': fiesta.pk}))
        self.assertContains(response, 'Robo War')
        self.assertContains(response, 'Mechanical Club')

    def test_05_prevent_sub_event_in_different_organization(self):
        """5. Verify sub-event cannot belong to a different organization, or be its own parent."""
        fiesta = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='FIESTA',
            venue='Auditorium',
            start_date=self.today,
            end_date=self.today,
            start_time='09:00:00',
            end_time='18:00:00',
        )

        other_org = Organization.objects.create(name='Other College', contact_email='o@o.com')

        # Sub-event in other org must fail
        invalid_sub = Event(
            organization=other_org,
            parent_event=fiesta,
            created_by=self.admin_user,
            title='Mismatched Sub Event',
            venue='Hall',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='12:00:00',
        )
        with self.assertRaises(ValidationError):
            invalid_sub.full_clean()

        # Self-parenting must fail
        fiesta.parent_event = fiesta
        with self.assertRaises(ValidationError):
            fiesta.full_clean()

    def test_06_prevent_invalid_dates_and_times(self):
        """6. Verify start/end date and time validations."""
        # End date earlier than start date
        invalid_dates = Event(
            organization=self.org,
            created_by=self.admin_user,
            title='Invalid Date Event',
            venue='Lab',
            start_date=self.tomorrow,
            end_date=self.today,  # Earlier than start_date
            start_time='10:00:00',
            end_time='12:00:00',
        )
        with self.assertRaises(ValidationError):
            invalid_dates.full_clean()

        # End time earlier than start time on same date
        invalid_times = Event(
            organization=self.org,
            created_by=self.admin_user,
            title='Invalid Time Event',
            venue='Lab',
            start_date=self.today,
            end_date=self.today,
            start_time='14:00:00',
            end_time='11:00:00',  # Earlier than start_time
        )
        with self.assertRaises(ValidationError):
            invalid_times.full_clean()

    def test_07_participant_registration(self):
        """7. Verify participant can register for an active published event."""
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='AI Workshop',
            venue='Seminar Hall',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='16:00:00',
            status='PUBLISHED',
            registration_required=True
        )

        self.client.login(username='student_alice', password='Password123!')
        response = self.client.post(reverse('events:event_register', kwargs={'pk': event.pk}), {
            'notes': 'Interested in Deep Learning and PyTorch.',
        })
        self.assertRedirects(response, reverse('events:my_registrations'))

        reg = EventRegistration.objects.filter(event=event, participant=self.participant).first()
        self.assertIsNotNone(reg)
        self.assertEqual(reg.status, 'REGISTERED')
        self.assertEqual(reg.notes, 'Interested in Deep Learning and PyTorch.')

    def test_08_prevent_duplicate_registrations(self):
        """8. Verify user cannot submit duplicate active registrations for the same event."""
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Web Development Bootcamp',
            venue='Lab 1',
            start_date=self.today,
            end_date=self.today,
            start_time='09:00:00',
            end_time='17:00:00',
            status='PUBLISHED'
        )

        # First registration
        EventRegistration.objects.create(event=event, participant=self.participant, status='REGISTERED')

        # Second registration attempt via view
        self.client.login(username='student_alice', password='Password123!')
        response = self.client.get(reverse('events:event_register', kwargs={'pk': event.pk}))
        # Redirects with warning that user is already registered
        self.assertRedirects(response, reverse('events:event_detail', kwargs={'pk': event.pk}))

    def test_09_prevent_registration_after_deadline(self):
        """9. Verify participant cannot register after the registration deadline."""
        past_deadline = timezone.now() - datetime.timedelta(days=1)
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Late Event',
            venue='Auditorium',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='16:00:00',
            registration_deadline=past_deadline,
            status='PUBLISHED'
        )

        invalid_reg = EventRegistration(
            event=event,
            participant=self.participant,
            status='REGISTERED'
        )
        with self.assertRaises(ValidationError):
            invalid_reg.full_clean()

    def test_10_enforce_participant_limits(self):
        """10. Verify registrations are blocked once max_participants is reached."""
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Exclusive Masterclass',
            venue='Boardroom',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='12:00:00',
            max_participants=1,
            status='PUBLISHED'
        )

        # Alice claims the 1 slot
        EventRegistration.objects.create(event=event, participant=self.participant, status='REGISTERED')

        # Bob attempts to register
        overflow_reg = EventRegistration(
            event=event,
            participant=self.other_user,
            status='REGISTERED'
        )
        with self.assertRaises(ValidationError):
            overflow_reg.full_clean()

    def test_11_prevent_unauthorized_event_modifications(self):
        """11. Verify ordinary volunteers cannot edit, publish or cancel events."""
        event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Admin Only Event',
            venue='Main Hall',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='12:00:00',
            status='DRAFT'
        )

        self.client.login(username='volunteer_joe', password='Password123!')

        # 1. Edit attempt -> 403 Forbidden
        resp = self.client.post(reverse('events:event_edit', kwargs={'pk': event.pk}), {'title': 'Hacked Title'})
        self.assertEqual(resp.status_code, 403)

        # 2. Publish attempt -> 403 Forbidden
        resp = self.client.get(reverse('events:event_publish', kwargs={'pk': event.pk}))
        self.assertEqual(resp.status_code, 403)

        # 3. Cancel attempt -> 403 Forbidden
        resp = self.client.get(reverse('events:event_cancel', kwargs={'pk': event.pk}))
        self.assertEqual(resp.status_code, 403)

    def test_12_event_visibility(self):
        """12. Verify event visibility permissions for public, draft, and organization-only events."""
        draft_event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Secret Draft Event',
            venue='Room 101',
            start_date=self.today,
            end_date=self.today,
            start_time='10:00:00',
            end_time='12:00:00',
            status='DRAFT'
        )

        org_only_event = Event.objects.create(
            organization=self.org,
            created_by=self.admin_user,
            title='Internal General Body Meeting',
            venue='Senate Room',
            start_date=self.today,
            end_date=self.today,
            start_time='15:00:00',
            end_time='17:00:00',
            visibility='ORGANIZATION_ONLY',
            status='PUBLISHED'
        )

        # Outsider user (not a member of self.org)
        self.client.login(username='student_alice', password='Password123!')

        # Draft event must be 403 for outsider
        resp = self.client.get(reverse('events:event_detail', kwargs={'pk': draft_event.pk}))
        self.assertEqual(resp.status_code, 403)

        # Org-only event must be 403 for non-member
        resp = self.client.get(reverse('events:event_detail', kwargs={'pk': org_only_event.pk}))
        self.assertEqual(resp.status_code, 403)

        # Volunteer user (member of self.org) CAN view org-only event
        self.client.login(username='volunteer_joe', password='Password123!')
        resp = self.client.get(reverse('events:event_detail', kwargs={'pk': org_only_event.pk}))
        self.assertEqual(resp.status_code, 200)

    def test_13_public_landing_page(self):
        """13. Verify public landing page renders hero, featured, upcoming, calendar, gallery, and about."""
        response = self.client.get(reverse('root'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Discover Events.')
        self.assertContains(response, 'Featured Events')
        self.assertContains(response, 'Upcoming Events')
        self.assertContains(response, 'Event Calendar')
        self.assertContains(response, 'Event Memories')
        self.assertContains(response, 'One Platform. Every Event.')
        self.assertContains(response, 'All rights reserved.')

    def test_14_authenticated_landing_page_shows_dashboard_link(self):
        """14. Verify authenticated user sees Dashboard link on landing page and is not redirected away."""
        self.client.login(username='student_alice', password='Password123!')
        response = self.client.get(reverse('root'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard')
        self.assertContains(response, 'Discover Events.')

    def test_15_student_and_volunteer_cannot_create_event(self):
        """15. Verify Student and Volunteer roles are prohibited from creating events."""
        # Student
        self.client.login(username='student_alice', password='Password123!')
        resp_student = self.client.get(reverse('events:event_create'))
        self.assertEqual(resp_student.status_code, 403)

        # Volunteer
        self.client.login(username='volunteer_joe', password='Password123!')
        resp_vol = self.client.get(reverse('events:event_create'))
        self.assertEqual(resp_vol.status_code, 403)
