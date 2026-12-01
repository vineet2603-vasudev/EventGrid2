"""
Models for the Organization Management Module in EventGrid.
Manages Organizations, Departments, SubDepartments, Clubs, and Memberships.
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


class Organization(models.Model):
    """
    Core Organization entity representing a college, university, company, or NGO.
    """
    TYPE_CHOICES = [
        ('COLLEGE', 'College'),
        ('UNIVERSITY', 'University'),
        ('COMPANY', 'Company'),
        ('OTHER', 'Other'),
    ]

    name = models.CharField(
        max_length=200,
        unique=True,
        help_text='Unique name of the organization.'
    )
    description = models.TextField(
        blank=True,
        help_text='Detailed overview or mission statement of the organization.'
    )
    organization_type = models.CharField(
        max_length=30,
        choices=TYPE_CHOICES,
        default='COLLEGE',
        help_text='Classification of the organization.'
    )
    address = models.TextField(
        blank=True,
        help_text='Physical or mailing address of the organization.'
    )
    contact_email = models.EmailField(
        help_text='Official contact email address for the organization.'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the organization was registered.'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text='Timestamp when organization details were last updated.'
    )

    class Meta:
        verbose_name = 'Organization'
        verbose_name_plural = 'Organizations'
        ordering = ['name']

    def __str__(self):
        return self.name


class Department(models.Model):
    """
    Academic or functional department belonging to an Organization (e.g. Computer Science, Mechanical).
    """
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='departments',
        help_text='The parent organization this department belongs to.'
    )
    name = models.CharField(
        max_length=150,
        help_text='Name of the department.'
    )
    description = models.TextField(
        blank=True,
        help_text='Brief description of the department.'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the department was created.'
    )

    class Meta:
        verbose_name = 'Department'
        verbose_name_plural = 'Departments'
        unique_together = ('organization', 'name')
        ordering = ['organization', 'name']

    def __str__(self):
        return f"{self.name} ({self.organization.name})"


class SubDepartment(models.Model):
    """
    Sub-division or division within a Department (e.g. AI & Data Science under CSE).
    """
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='sub_departments',
        help_text='The parent department this sub-department belongs to.'
    )
    name = models.CharField(
        max_length=150,
        help_text='Name of the sub-department.'
    )
    description = models.TextField(
        blank=True,
        help_text='Brief description of the sub-department.'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the sub-department was created.'
    )

    class Meta:
        verbose_name = 'Sub-Department'
        verbose_name_plural = 'Sub-Departments'
        unique_together = ('department', 'name')
        ordering = ['department', 'name']

    def __str__(self):
        return f"{self.name} - {self.department.name}"


class Club(models.Model):
    """
    Student, volunteer, or professional club operating within an Organization.
    Can be a Central Club (like SAC) or tied to a Department/Sub-department.
    """
    CLUB_TYPES = [
        ('DEPARTMENTAL', 'Departmental Club'),
        ('CENTRAL', 'Central Club'),
        ('OTHER', 'Other'),
    ]

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='clubs',
        help_text='The organization to which this club belongs.'
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clubs',
        help_text='Optional department for departmental clubs.'
    )
    sub_department = models.ForeignKey(
        SubDepartment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clubs',
        help_text='Optional sub-department for specialized clubs.'
    )
    name = models.CharField(
        max_length=150,
        help_text='Name of the club (e.g. Coding Club, Robotics Society, SAC).'
    )
    description = models.TextField(
        blank=True,
        help_text='Club objectives, activities, and purpose.'
    )
    club_type = models.CharField(
        max_length=30,
        choices=CLUB_TYPES,
        default='DEPARTMENTAL',
        help_text='Classification of the club.'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the club was created.'
    )

    class Meta:
        verbose_name = 'Club'
        verbose_name_plural = 'Clubs'
        unique_together = ('organization', 'name')
        ordering = ['organization', 'name']

    def clean(self):
        """
        Validate departmental relationships to avoid organizational mismatch.
        """
        super().clean()
        if self.department and self.organization_id:
            if self.department.organization_id != self.organization_id:
                raise ValidationError({
                    'department': 'The selected department does not belong to the selected organization.'
                })

        if self.sub_department:
            if self.sub_department.department.organization_id != self.organization_id:
                raise ValidationError({
                    'sub_department': 'The selected sub-department does not belong to this organization.'
                })
            if self.department and self.sub_department.department_id != self.department_id:
                raise ValidationError({
                    'sub_department': 'The selected sub-department does not belong to the selected department.'
                })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.organization.name})"


class Membership(models.Model):
    """
    Associates a User with an Organization and optionally a specific Department and Club,
    granting a specific functional role (Admin, Manager, Team Lead, Volunteer).
    """
    ROLE_CHOICES = [
        ('ADMIN', 'Organization Admin'),
        ('MANAGER', 'Manager'),
        ('TEAM_LEAD', 'Team Lead'),
        ('VOLUNTEER', 'Volunteer'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='memberships',
        help_text='The user holding this membership.'
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='memberships',
        help_text='The organization in which the membership is held.'
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='memberships',
        help_text='Optional specific department association.'
    )
    club = models.ForeignKey(
        Club,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='memberships',
        help_text='Optional specific club association.'
    )
    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
        default='VOLUNTEER',
        help_text='Functional role assigned for this membership.'
    )
    joined_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the membership began.'
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Whether this membership is currently active.'
    )

    class Meta:
        verbose_name = 'Membership'
        verbose_name_plural = 'Memberships'
        ordering = ['-joined_at']

    def clean(self):
        """
        Validate organizational consistency and prevent duplicate active memberships.
        """
        super().clean()
        # 1. Validate that department belongs to organization
        if self.department and self.organization_id:
            if self.department.organization_id != self.organization_id:
                raise ValidationError({
                    'department': 'The selected department does not belong to this organization.'
                })

        # 2. Validate that club belongs to organization
        if self.club and self.organization_id:
            if self.club.organization_id != self.organization_id:
                raise ValidationError({
                    'club': 'The selected club does not belong to this organization.'
                })
            # If club has a department and membership has department, they should match
            if self.club.department and self.department:
                if self.club.department_id != self.department_id:
                    raise ValidationError({
                        'department': 'The selected department does not match the club department.'
                    })

        # 3. Prevent duplicate active memberships for the same user and club/organization
        if self.is_active and self.user_id and self.organization_id:
            if self.club_id:
                existing = Membership.objects.filter(
                    user_id=self.user_id,
                    club_id=self.club_id,
                    is_active=True
                )
                if self.pk:
                    existing = existing.exclude(pk=self.pk)
                if existing.exists():
                    raise ValidationError('This user already has an active membership in this club.')
            else:
                # Organization-level membership (without a club)
                existing = Membership.objects.filter(
                    user_id=self.user_id,
                    organization_id=self.organization_id,
                    club__isnull=True,
                    is_active=True
                )
                if self.pk:
                    existing = existing.exclude(pk=self.pk)
                if existing.exists():
                    raise ValidationError('This user already has an active general membership in this organization.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        target = self.club.name if self.club else self.organization.name
        return f"{self.user.username} - {self.get_role_display()} at {target}"
