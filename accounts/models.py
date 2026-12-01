"""
Models for the Accounts & Authentication module of EventGrid.
Maintains UserProfile (with exactly 4 roles: ADMIN, MANAGER, VOLUNTEER, STUDENT)
and VolunteerProfile (with system-generated unique volunteer_id and skills).
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import FileExtensionValidator
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    """
    Profile extension for Django's built-in User model.
    Stores supplementary details such as full name, phone number, profile picture,
    and the single authoritative role for the 4-role architecture.
    """
    ROLE_CHOICES = [
        ('ADMIN', 'Admin'),
        ('MANAGER', 'Manager'),
        ('VOLUNTEER', 'Volunteer'),
        ('STUDENT', 'User/Student'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
        help_text='The associated Django authentication user.'
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='STUDENT',
        help_text='Authoritative role of this user.'
    )
    full_name = models.CharField(
        max_length=150,
        blank=True,
        help_text="User's full name."
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        help_text='Contact phone number.'
    )
    profile_picture = models.FileField(
        upload_to='profile_pictures/',
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp', 'gif'])],
        help_text='Optional profile picture (jpg, jpeg, png, webp, gif).'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the profile was created.'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text='Timestamp when the profile was last updated.'
    )

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'
        ordering = ['-created_at']

    @property
    def is_admin(self):
        return self.user.is_superuser or self.role == 'ADMIN'

    @property
    def is_manager(self):
        return self.is_admin or self.role == 'MANAGER'

    @property
    def is_volunteer(self):
        return self.role == 'VOLUNTEER'

    @property
    def is_student(self):
        return self.role == 'STUDENT'

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class VolunteerProfile(models.Model):
    """
    Specialized volunteer profile storing a unique, system-generated Volunteer ID
    and operational skills.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='volunteer_profile',
        help_text='Associated volunteer account.'
    )
    volunteer_id = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
        help_text='Unique, system-generated Volunteer ID (e.g. VOL-10001).'
    )
    skills = models.TextField(
        blank=True,
        help_text='Volunteer skills, capabilities, and certifications.'
    )
    total_events = models.PositiveIntegerField(
        default=0,
        help_text='Total historical/assigned events count.'
    )
    attended_events = models.PositiveIntegerField(
        default=0,
        help_text='Total attended events count.'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when volunteer profile was created.'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text='Timestamp when volunteer profile was last updated.'
    )

    class Meta:
        verbose_name = 'Volunteer Profile'
        verbose_name_plural = 'Volunteer Profiles'
        ordering = ['volunteer_id']

    def save(self, *args, **kwargs):
        if not self.volunteer_id:
            last_profile = VolunteerProfile.objects.order_by('-id').first()
            base_num = 10001 if not last_profile else (10000 + last_profile.id + 1)
            candidate = f"VOL-{base_num}"
            while VolunteerProfile.objects.filter(volunteer_id=candidate).exists():
                base_num += 1
                candidate = f"VOL-{base_num}"
            self.volunteer_id = candidate
        super().save(*args, **kwargs)

    @property
    def attendance_rate(self):
        if self.total_events > 0:
            return round((self.attended_events / self.total_events) * 100.0, 1)
        return 0.0

    def __str__(self):
        return f"{self.volunteer_id} - {self.user.username}"


@receiver(post_save, sender=User)
def create_or_save_user_profile(sender, instance, created, **kwargs):
    """
    Signal handler ensuring that every User has an associated UserProfile.
    Superusers automatically receive the ADMIN role.
    """
    if created:
        role = 'ADMIN' if instance.is_superuser else 'STUDENT'
        UserProfile.objects.create(user=instance, role=role)
    else:
        profile, _ = UserProfile.objects.get_or_create(user=instance)
        if instance.is_superuser and profile.role != 'ADMIN':
            profile.role = 'ADMIN'
            profile.save(update_fields=['role'])
