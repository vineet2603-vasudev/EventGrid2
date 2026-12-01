"""
Unit and integration tests for the Accounts & Authentication module in EventGrid.
Tests all 10 core scenarios specified in the project requirements.
"""
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import UserProfile


class AccountsAuthenticationTests(TestCase):
    """
    Test suite for user registration, authentication, profile management, and password change.
    """

    def setUp(self):
        self.client = Client()
        self.register_url = reverse('accounts:register')
        self.login_url = reverse('accounts:login')
        self.logout_url = reverse('accounts:logout')
        self.profile_url = reverse('accounts:profile')
        self.edit_profile_url = reverse('accounts:edit_profile')
        self.change_password_url = reverse('accounts:change_password')
        self.dashboard_url = reverse('dashboard')

        # Standard test user
        self.test_password = 'ValidPassword123!'
        self.user = User.objects.create_user(
            username='testvolunteer',
            email='volunteer@example.com',
            password=self.test_password
        )
        self.profile, _ = UserProfile.objects.get_or_create(user=self.user)
        self.profile.full_name = 'Volunteer User'
        self.profile.phone_number = '555-0199'
        self.profile.save()

    def test_01_new_user_registration(self):
        """1. Verify that a new user can register successfully and profile is created."""
        response = self.client.post(self.register_url, {
            'username': 'newuser',
            'full_name': 'New Event Volunteer',
            'email': 'newuser@example.com',
            'password': 'SecurePassword456!',
            'confirm_password': 'SecurePassword456!',
        })
        # Successful registration redirects to login page
        self.assertRedirects(response, self.login_url)

        # Verify user exists in database and password is correct
        created_user = User.objects.filter(username='newuser').first()
        self.assertIsNotNone(created_user)
        self.assertEqual(created_user.email, 'newuser@example.com')
        self.assertTrue(created_user.check_password('SecurePassword456!'))

        # Verify associated UserProfile was created with full_name
        self.assertTrue(hasattr(created_user, 'profile'))
        self.assertEqual(created_user.profile.full_name, 'New Event Volunteer')

    def test_02_duplicate_username_registration(self):
        """2. Verify that registration rejects duplicate usernames (case-insensitive)."""
        response = self.client.post(self.register_url, {
            'username': 'TestVolunteer',  # Case variation of testvolunteer
            'full_name': 'Another Volunteer',
            'email': 'different@example.com',
            'password': 'ValidPassword123!',
            'confirm_password': 'ValidPassword123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'username', 'A user with that username already exists. Please choose another.')

    def test_03_duplicate_email_registration(self):
        """3. Verify that registration rejects duplicate email addresses."""
        response = self.client.post(self.register_url, {
            'username': 'distinctuser',
            'full_name': 'Distinct Volunteer',
            'email': 'volunteer@example.com',  # Already used by testvolunteer
            'password': 'ValidPassword123!',
            'confirm_password': 'ValidPassword123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'email', 'An account with this email address already exists. Please log in or use another email.')

    def test_04_password_mismatch(self):
        """4. Verify that registration rejects mismatching passwords."""
        response = self.client.post(self.register_url, {
            'username': 'mismatchuser',
            'full_name': 'Mismatch Test',
            'email': 'mismatch@example.com',
            'password': 'StrongPassword123!',
            'confirm_password': 'DifferentPassword456!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'confirm_password', 'Passwords do not match. Please re-enter.')

    def test_05_successful_login_with_username_and_email(self):
        """5. Verify successful login using both username and email identifier."""
        # A. Login using username
        response_username = self.client.post(self.login_url, {
            'login_identifier': 'testvolunteer',
            'password': self.test_password,
        })
        self.assertRedirects(response_username, self.dashboard_url)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

        # Log out
        self.client.logout()

        # B. Login using email address
        response_email = self.client.post(self.login_url, {
            'login_identifier': 'volunteer@example.com',
            'password': self.test_password,
        })
        self.assertRedirects(response_email, self.dashboard_url)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_06_invalid_login_credentials(self):
        """6. Verify that invalid login credentials fail with an error message."""
        response = self.client.post(self.login_url, {
            'login_identifier': 'testvolunteer',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(len(response.context['form'].non_field_errors()) > 0)

    def test_07_successful_logout(self):
        """7. Verify that authenticated users can log out securely."""
        self.client.login(username='testvolunteer', password=self.test_password)
        self.assertIn('_auth_user_id', self.client.session)

        response = self.client.get(self.logout_url)
        self.assertRedirects(response, self.login_url)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_08_accessing_dashboard_without_login(self):
        """8. Verify that unauthenticated access to dashboard/profile redirects to login."""
        # Dashboard redirect
        dash_response = self.client.get(self.dashboard_url)
        expected_dash_redirect = f"{self.login_url}?next={self.dashboard_url}"
        self.assertRedirects(dash_response, expected_dash_redirect)

        # Profile redirect
        prof_response = self.client.get(self.profile_url)
        expected_prof_redirect = f"{self.login_url}?next={self.profile_url}"
        self.assertRedirects(prof_response, expected_prof_redirect)

    def test_09_viewing_and_updating_profile(self):
        """9. Verify viewing and updating user profile details."""
        self.client.login(username='testvolunteer', password=self.test_password)

        # View profile
        view_response = self.client.get(self.profile_url)
        self.assertEqual(view_response.status_code, 200)
        self.assertContains(view_response, 'Volunteer User')
        self.assertContains(view_response, '555-0199')

        # Update profile
        update_response = self.client.post(self.edit_profile_url, {
            'full_name': 'Updated Volunteer Name',
            'email': 'updated_volunteer@example.com',
            'phone_number': '555-9988',
        })
        self.assertRedirects(update_response, self.profile_url)

        # Verify DB updates
        self.user.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(self.user.email, 'updated_volunteer@example.com')
        self.assertEqual(self.profile.full_name, 'Updated Volunteer Name')
        self.assertEqual(self.profile.phone_number, '555-9988')

    def test_10_password_change(self):
        """10. Verify changing user password using Django's built-in functionality."""
        self.client.login(username='testvolunteer', password=self.test_password)

        new_password = 'BrandNewPassword789!'
        response = self.client.post(self.change_password_url, {
            'old_password': self.test_password,
            'new_password1': new_password,
            'new_password2': new_password,
        })
        self.assertRedirects(response, self.profile_url)

        # Verify new password works in database
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertFalse(self.user.check_password(self.test_password))
