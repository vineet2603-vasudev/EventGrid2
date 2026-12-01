"""
Unit and integration tests for the Organization Management Module in EventGrid.
Tests organization creation, departments, clubs, memberships, duplicate rules, and permission checks.
"""
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from organizations.models import Organization, Department, SubDepartment, Club, Membership


class OrganizationManagementTests(TestCase):
    """
    Test suite verifying organization hierarchy, membership rules, validation, and authorization.
    """

    def setUp(self):
        self.client = Client()

        # Users
        self.admin_user = User.objects.create_user(
            username='orgadmin',
            email='admin@apex.edu',
            password='AdminPassword123!'
        )
        self.volunteer_user = User.objects.create_user(
            username='volunteer1',
            email='vol1@apex.edu',
            password='VolunteerPassword123!'
        )
        self.outsider_user = User.objects.create_user(
            username='outsider',
            email='out@other.edu',
            password='OutsiderPassword123!'
        )

        # Organization
        self.org = Organization.objects.create(
            name='Apex Institute of Technology',
            organization_type='COLLEGE',
            contact_email='info@apex.edu',
            address='100 Tech Blvd',
            description='Premier engineering and technology institute.'
        )

        # Grant admin_user the ADMIN role in self.org
        self.admin_membership = Membership.objects.create(
            user=self.admin_user,
            organization=self.org,
            role='ADMIN',
            is_active=True
        )

    def test_01_create_organization_and_auto_assign_admin(self):
        """1. Verify creating an organization via view automatically assigns the creator as Organization Admin."""
        self.client.login(username='outsider', password='OutsiderPassword123!')
        response = self.client.post(reverse('organizations:organization_create'), {
            'name': 'Green Earth Foundation',
            'organization_type': 'OTHER',
            'contact_email': 'contact@greenearth.org',
            'address': '20 Eco Park',
            'description': 'Environmental conservation organization.',
        })
        new_org = Organization.objects.filter(name='Green Earth Foundation').first()
        self.assertIsNotNone(new_org)
        self.assertRedirects(response, reverse('organizations:organization_detail', kwargs={'pk': new_org.pk}))

        # Verify creator is enrolled as Organization Admin
        membership = Membership.objects.filter(user=self.outsider_user, organization=new_org).first()
        self.assertIsNotNone(membership)
        self.assertEqual(membership.role, 'ADMIN')
        self.assertTrue(membership.is_active)

    def test_02_create_departments_and_subdepartments(self):
        """2. Verify creating departments and subdepartments and preventing duplicates within same parent."""
        # Create department
        dept = Department.objects.create(
            organization=self.org,
            name='Computer Science & Engineering',
            description='CSE Department'
        )
        self.assertEqual(dept.organization, self.org)

        # Sub-department
        sub_dept = SubDepartment.objects.create(
            department=dept,
            name='AI & Data Science Lab',
            description='Artificial Intelligence research wing'
        )
        self.assertEqual(sub_dept.department, dept)

        # Duplicate department name in same organization must fail
        with self.assertRaises(Exception):
            Department.objects.create(
                organization=self.org,
                name='Computer Science & Engineering'
            )

        # Duplicate sub-department name in same department must fail
        with self.assertRaises(Exception):
            SubDepartment.objects.create(
                department=dept,
                name='AI & Data Science Lab'
            )

    def test_03_create_departmental_and_central_clubs(self):
        """3. Verify creating central clubs (no department) and departmental clubs, with duplicate prevention."""
        dept = Department.objects.create(
            organization=self.org,
            name='Mechanical Engineering'
        )

        # Central Club (e.g. SAC)
        central_club = Club.objects.create(
            organization=self.org,
            name='Student Activity Center (SAC)',
            club_type='CENTRAL',
            description='Apex SAC body'
        )
        self.assertIsNone(central_club.department)
        self.assertEqual(central_club.club_type, 'CENTRAL')

        # Departmental Club
        dept_club = Club.objects.create(
            organization=self.org,
            department=dept,
            name='Robotics & Mechatronics Society',
            club_type='DEPARTMENTAL',
            description='Departmental club for robotics projects'
        )
        self.assertEqual(dept_club.department, dept)

        # Duplicate club name within same organization must fail
        with self.assertRaises(Exception):
            Club.objects.create(
                organization=self.org,
                name='Student Activity Center (SAC)'
            )

    def test_04_add_user_to_organization_membership(self):
        """4. Verify enrolling a user with a specific role into an organization."""
        self.client.login(username='orgadmin', password='AdminPassword123!')
        response = self.client.post(
            reverse('organizations:membership_add', kwargs={'pk': self.org.pk}),
            {
                'user': self.volunteer_user.pk,
                'role': 'VOLUNTEER',
                'is_active': True,
            }
        )
        self.assertRedirects(response, reverse('organizations:membership_list', kwargs={'pk': self.org.pk}))

        # Verify membership in DB
        m = Membership.objects.filter(user=self.volunteer_user, organization=self.org, club__isnull=True).first()
        self.assertIsNotNone(m)
        self.assertEqual(m.role, 'VOLUNTEER')
        self.assertTrue(m.is_active)

    def test_05_different_roles_in_different_clubs(self):
        """5. Verify the same user can hold different roles in different clubs of the same organization."""
        club_coding = Club.objects.create(organization=self.org, name='Coding Club')
        club_music = Club.objects.create(organization=self.org, name='Music Club')

        # Role 1: Team Lead in Coding Club
        m1 = Membership.objects.create(
            user=self.volunteer_user,
            organization=self.org,
            club=club_coding,
            role='TEAM_LEAD',
            is_active=True
        )

        # Role 2: Volunteer in Music Club
        m2 = Membership.objects.create(
            user=self.volunteer_user,
            organization=self.org,
            club=club_music,
            role='VOLUNTEER',
            is_active=True
        )

        self.assertEqual(m1.role, 'TEAM_LEAD')
        self.assertEqual(m2.role, 'VOLUNTEER')
        self.assertNotEqual(m1.pk, m2.pk)

    def test_06_prevent_duplicate_active_memberships(self):
        """6. Verify that duplicate active memberships for the same user and club are prevented."""
        club_sports = Club.objects.create(organization=self.org, name='Sports Club')

        # First active membership
        Membership.objects.create(
            user=self.volunteer_user,
            organization=self.org,
            club=club_sports,
            role='VOLUNTEER',
            is_active=True
        )

        # Second active membership for same user & same club must raise ValidationError
        duplicate_membership = Membership(
            user=self.volunteer_user,
            organization=self.org,
            club=club_sports,
            role='TEAM_LEAD',
            is_active=True
        )
        with self.assertRaises(ValidationError):
            duplicate_membership.full_clean()

    def test_07_prevent_club_or_dept_association_with_another_organization(self):
        """7. Verify validation prevents associating departments or clubs across different organizations."""
        other_org = Organization.objects.create(
            name='Beacon University',
            contact_email='info@beacon.edu'
        )
        dept_in_other_org = Department.objects.create(
            organization=other_org,
            name='Civil Engineering'
        )

        # Attempt to create club in self.org pointing to dept of other_org
        invalid_club = Club(
            organization=self.org,
            department=dept_in_other_org,
            name='Civil Society'
        )
        with self.assertRaises(ValidationError):
            invalid_club.full_clean()

        # Attempt to create membership in self.org pointing to dept of other_org
        invalid_membership = Membership(
            user=self.volunteer_user,
            organization=self.org,
            department=dept_in_other_org,
            role='VOLUNTEER',
            is_active=True
        )
        with self.assertRaises(ValidationError):
            invalid_membership.full_clean()

    def test_08_prevent_unauthorized_users_from_modifying_organization(self):
        """8. Verify server-side authorization stops non-admin users from modifying organization data."""
        # Enroll volunteer_user as VOLUNTEER
        Membership.objects.create(
            user=self.volunteer_user,
            organization=self.org,
            role='VOLUNTEER',
            is_active=True
        )

        self.client.login(username='volunteer1', password='VolunteerPassword123!')

        # 1. Attempt to edit organization -> 403 Forbidden
        edit_url = reverse('organizations:organization_edit', kwargs={'pk': self.org.pk})
        resp = self.client.post(edit_url, {'name': 'Hacked Name', 'contact_email': 'h@h.com'})
        self.assertEqual(resp.status_code, 403)

        # 2. Attempt to add department -> 403 Forbidden
        add_dept_url = reverse('organizations:department_add', kwargs={'pk': self.org.pk})
        resp = self.client.post(add_dept_url, {'name': 'Unauthorized Dept'})
        self.assertEqual(resp.status_code, 403)

        # 3. Attempt to add club -> 403 Forbidden
        add_club_url = reverse('organizations:club_add', kwargs={'pk': self.org.pk})
        resp = self.client.post(add_club_url, {'name': 'Unauthorized Club'})
        self.assertEqual(resp.status_code, 403)

        # 4. Attempt to add member -> 403 Forbidden
        add_member_url = reverse('organizations:membership_add', kwargs={'pk': self.org.pk})
        resp = self.client.post(add_member_url, {'user': self.outsider_user.pk, 'role': 'ADMIN'})
        self.assertEqual(resp.status_code, 403)
