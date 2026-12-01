"""
Unit and integration tests for the ML-based Volunteer Recommendation System in EventGrid.
Tests VolunteerFeedback, DecisionTreeClassifier training conditions, Joblib persistence,
rule-based fallback, conflict exclusions, and manager approval workflows.
"""
import datetime
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from organizations.models import Organization, Membership
from events.models import Event
from operations.models import VolunteerApplication, VolunteerAssignment
from recommendations.models import VolunteerFeedback, MLModelMetadata
from recommendations.ml_engine import (
    train_decision_tree_model,
    prepare_training_dataset,
    MIN_TRAINING_SAMPLES,
)
from recommendations.services import get_recommended_volunteers


class VolunteerRecommendationTests(TestCase):
    """
    Test suite for Volunteer Recommendations and DecisionTree ML Engine.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.manager = User.objects.create_user(username='rec_manager', password='Password123!', is_staff=True)
        self.volunteer1 = User.objects.create_user(username='cand_alice', password='Password123!')
        self.volunteer2 = User.objects.create_user(username='cand_bob', password='Password123!')
        self.volunteer3 = User.objects.create_user(username='cand_charlie', password='Password123!')
        self.outsider = User.objects.create_user(username='rec_outsider', password='Password123!')

        # Organization & Admin Membership
        self.org = Organization.objects.create(name='Tech Innovation Guild', contact_email='info@tig.org')
        Membership.objects.create(user=self.manager, organization=self.org, role='ADMIN', is_active=True)

        # Baseline dates
        self.event_date = timezone.now().date() + datetime.timedelta(days=15)

        # Main Event
        self.event = Event.objects.create(
            organization=self.org,
            created_by=self.manager,
            title='AI Hackathon 2026',
            venue='Auditorium 1',
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='PUBLISHED'
        )

        # Applications
        self.app1 = VolunteerApplication.objects.create(
            event=self.event,
            volunteer=self.volunteer1,
            skills='Python, PyTorch, Linux, Technical AV setup',
            experience='Previous college tech fest AV runner',
            preferred_role='Technical Volunteer',
            status='APPROVED',
            reviewed_by=self.manager
        )

        self.app2 = VolunteerApplication.objects.create(
            event=self.event,
            volunteer=self.volunteer2,
            skills='Hospitality, Guest handling, Reception, Badging',
            experience='Front desk host',
            preferred_role='Hospitality Desk',
            status='APPROVED',
            reviewed_by=self.manager
        )

        self.app3 = VolunteerApplication.objects.create(
            event=self.event,
            volunteer=self.volunteer3,
            skills='Hardware, Audio mixing, Cables',
            experience='Sound engineer assistant',
            preferred_role='Technical Volunteer',
            status='APPROVED',
            reviewed_by=self.manager
        )

    def test_01_create_volunteer_feedback(self):
        """1. Verify manager can submit feedback for a completed assignment."""
        assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer1,
            assigned_role='Technical Volunteer',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='COMPLETED'
        )

        self.client.login(username='rec_manager', password='Password123!')
        response = self.client.post(reverse('recommendations:volunteer_feedback', kwargs={'assignment_id': assignment.pk}), {
            'suitability': 'SUITABLE',
            'feedback_notes': 'Handled sound booth and projectors with zero latency issues.',
        })
        self.assertEqual(response.status_code, 302)

        fb = VolunteerFeedback.objects.filter(volunteer_assignment=assignment).first()
        self.assertIsNotNone(fb)
        self.assertEqual(fb.suitability, 'SUITABLE')
        self.assertEqual(fb.reviewed_by, self.manager)

    def test_02_prevent_unauthorized_feedback(self):
        """2. Verify non-managers cannot submit volunteer feedback."""
        assignment = VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer1,
            assigned_role='Technical Volunteer',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time='09:00:00',
            end_time='18:00:00',
            status='COMPLETED'
        )

        self.client.login(username='rec_outsider', password='Password123!')
        response = self.client.post(reverse('recommendations:volunteer_feedback', kwargs={'assignment_id': assignment.pk}), {
            'suitability': 'SUITABLE',
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(VolunteerFeedback.objects.filter(volunteer_assignment=assignment).exists())

    def test_03_handling_insufficient_training_data(self):
        """3. Verify ML engine safely prevents training when samples < MIN_TRAINING_SAMPLES."""
        # Reset metadata
        meta = MLModelMetadata.get_current()
        meta.is_trained = False
        meta.save()

        # Only 2 feedback records exist
        for i, u in enumerate([self.volunteer1, self.volunteer2]):
            asg = VolunteerAssignment.objects.create(
                event=self.event,
                volunteer=u,
                assigned_role='Role',
                assigned_by=self.manager,
                start_date=self.event_date,
                end_date=self.event_date,
                start_time='09:00:00',
                end_time='18:00:00',
                status='COMPLETED'
            )
            VolunteerFeedback.objects.create(
                volunteer_assignment=asg,
                reviewed_by=self.manager,
                suitability='SUITABLE' if i == 0 else 'NOT_SUITABLE'
            )

        success, msg = train_decision_tree_model()
        self.assertFalse(success)
        self.assertIn('Insufficient labeled training data', msg)

        meta.refresh_from_db()
        self.assertFalse(meta.is_trained)

    def test_04_handling_single_class_dataset(self):
        """4. Verify ML engine refuses to train if dataset lacks class diversity (all SUITABLE)."""
        # Create 8 samples, but all are SUITABLE
        for i in range(8):
            u = User.objects.create_user(username=f'user_single_{i}', password='Password123!')
            VolunteerApplication.objects.create(event=self.event, volunteer=u, status='APPROVED')
            asg = VolunteerAssignment.objects.create(
                event=self.event,
                volunteer=u,
                assigned_role='Tech',
                assigned_by=self.manager,
                start_date=self.event_date,
                end_date=self.event_date,
                start_time='09:00:00',
                end_time='18:00:00',
                status='COMPLETED'
            )
            VolunteerFeedback.objects.create(
                volunteer_assignment=asg,
                reviewed_by=self.manager,
                suitability='SUITABLE'  # All positive!
            )

        success, msg = train_decision_tree_model()
        self.assertFalse(success)
        self.assertIn('contains only one target class', msg)

    def test_05_train_decision_tree_model_when_sufficient_data(self):
        """5. Verify DecisionTreeClassifier trains and persists model with Joblib when data is sufficient."""
        # Create 6 SUITABLE and 3 NOT_SUITABLE samples (total 9 >= 6)
        for i in range(9):
            u = User.objects.create_user(username=f'diverse_u_{i}', password='Password123!')
            skills = 'Python, AI, Hardware' if i < 6 else 'Painting, Dance'
            pref = 'Technical Volunteer' if i < 6 else 'Art Crew'
            VolunteerApplication.objects.create(
                event=self.event,
                volunteer=u,
                skills=skills,
                preferred_role=pref,
                status='APPROVED'
            )
            asg = VolunteerAssignment.objects.create(
                event=self.event,
                volunteer=u,
                assigned_role='Technical Volunteer',
                assigned_by=self.manager,
                start_date=self.event_date,
                end_date=self.event_date,
                start_time='09:00:00',
                end_time='18:00:00',
                status='COMPLETED'
            )
            VolunteerFeedback.objects.create(
                volunteer_assignment=asg,
                reviewed_by=self.manager,
                suitability='SUITABLE' if i < 6 else 'NOT_SUITABLE'
            )

        success, msg = train_decision_tree_model()
        self.assertTrue(success)
        self.assertIn('Trained successfully', msg)

        meta = MLModelMetadata.get_current()
        self.assertTrue(meta.is_trained)
        self.assertEqual(meta.sample_count, 9)
        self.assertIsNotNone(meta.accuracy)

    def test_06_rule_based_fallback_recommendations(self):
        """6. Verify transparent rule-based fallback correctly ranks candidates when ML is not active."""
        meta = MLModelMetadata.get_current()
        meta.is_trained = False
        meta.save()

        rec = get_recommended_volunteers(self.event, required_role='Technical Volunteer')
        candidates = rec['candidates']

        self.assertFalse(rec['is_ml_active'])
        self.assertTrue(len(candidates) >= 2)

        # Alice (technical skills + Technical Volunteer pref) should rank higher than Bob (Hospitality)
        top_cand = candidates[0]
        self.assertEqual(top_cand['volunteer'], self.volunteer1)
        self.assertEqual(top_cand['method'], 'Rule-based Fallback')
        self.assertGreater(top_cand['score'], 50.0)

    def test_07_ml_recommendations_when_trained(self):
        """7. Verify ML Decision Tree is invoked for scoring when model is trained."""
        # Train model first with sufficient diverse data
        self.test_05_train_decision_tree_model_when_sufficient_data()

        rec = get_recommended_volunteers(self.event, required_role='Technical Volunteer')
        self.assertTrue(rec['is_ml_active'])
        self.assertTrue(len(rec['candidates']) > 0)
        self.assertEqual(rec['candidates'][0]['method'], 'ML Decision Tree')

    def test_08_exclude_volunteers_with_overlapping_assignments(self):
        """8. Verify volunteers with overlapping active assignments are excluded by hard business rules."""
        # Assign Alice during the same timeframe
        VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer1,
            assigned_role='Stage Lead',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time=self.event.start_time,
            end_time=self.event.end_time,
            status='CONFIRMED'
        )

        rec = get_recommended_volunteers(self.event, required_role='Technical Volunteer')
        recommended_user_ids = [c['volunteer'].id for c in rec['candidates']]

        # Alice must be completely excluded!
        self.assertNotIn(self.volunteer1.id, recommended_user_ids)

    def test_09_exclude_already_assigned_volunteers_for_same_role(self):
        """9. Verify volunteer already assigned to this event for this role is excluded."""
        VolunteerAssignment.objects.create(
            event=self.event,
            volunteer=self.volunteer3,
            assigned_role='Technical Volunteer',
            assigned_by=self.manager,
            start_date=self.event_date,
            end_date=self.event_date,
            start_time=self.event.start_time,
            end_time=self.event.end_time,
            status='CONFIRMED'
        )

        rec = get_recommended_volunteers(self.event, required_role='Technical Volunteer')
        recommended_user_ids = [c['volunteer'].id for c in rec['candidates']]
        self.assertNotIn(self.volunteer3.id, recommended_user_ids)

    def test_10_recommendations_do_not_automatically_assign(self):
        """10. Verify retrieving recommendations does not automatically create assignments."""
        assignments_before = VolunteerAssignment.objects.count()
        get_recommended_volunteers(self.event, required_role='Technical Volunteer')
        assignments_after = VolunteerAssignment.objects.count()
        self.assertEqual(assignments_before, assignments_after)

    def test_11_manager_approval_creates_valid_assignments(self):
        """11. Verify manager can select recommended candidates and create assignments."""
        self.client.login(username='rec_manager', password='Password123!')
        response = self.client.post(reverse('recommendations:approve_recommended_volunteers', kwargs={'event_id': self.event.pk}), {
            'required_role': 'Technical Volunteer',
            'selected_volunteers': [self.volunteer1.pk, self.volunteer3.pk],
        })
        self.assertEqual(response.status_code, 302)

        asg1 = VolunteerAssignment.objects.filter(event=self.event, volunteer=self.volunteer1, assigned_role='Technical Volunteer').first()
        self.assertIsNotNone(asg1)
        self.assertEqual(asg1.status, 'CONFIRMED')
        self.assertEqual(asg1.assigned_by, self.manager)

    def test_12_prevent_unauthorized_model_training(self):
        """12. Verify regular users cannot trigger model training."""
        self.client.login(username='cand_alice', password='Password123!')
        response = self.client.post(reverse('recommendations:train_model'))
        self.assertEqual(response.status_code, 403)
