"""
Models for the Accounts & Authentication module of EventGrid.
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import FileExtensionValidator
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    """
    Profile extension for Django's built-in User model.
    Stores supplementary details such as full name, phone number, and profile picture.
    Note: Organization-specific roles (Manager, Volunteer, Team Lead) will be handled
    in a future Membership model rather than hardcoding global roles here.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
        help_text='The associated Django authentication user.'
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

    def __str__(self):
        return f"{self.user.username}'s Profile"


@receiver(post_save, sender=User)
def create_or_save_user_profile(sender, instance, created, **kwargs):
    """
    Signal handler ensuring that every User has an associated UserProfile.
    Creates a UserProfile when a new User is created, or ensures existence upon update.
    """
    if created:
        UserProfile.objects.create(user=instance)
    else:
        UserProfile.objects.get_or_create(user=instance)
