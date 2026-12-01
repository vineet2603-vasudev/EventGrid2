"""
Models for the ML-based Volunteer Recommendation System in EventGrid.
Provides VolunteerFeedback as the target training label and MLModelMetadata for model audit tracking.
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from events.permissions import can_manage_event
from operations.models import VolunteerAssignment


class VolunteerFeedback(models.Model):
    """
    Manager evaluation of volunteer performance following an operational assignment.
    Serves as the authentic ground-truth label for DecisionTreeClassifier training.
    """
    SUITABILITY_CHOICES = [
        ('SUITABLE', 'Suitable'),
        ('NOT_SUITABLE', 'Not Suitable'),
    ]

    volunteer_assignment = models.OneToOneField(
        VolunteerAssignment,
        on_delete=models.CASCADE,
        related_name='feedback',
        help_text='The completed or evaluated volunteer operational assignment.'
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='volunteer_feedbacks_given',
        help_text='Event Manager who submitted this evaluation.'
    )
    suitability = models.CharField(
        max_length=20,
        choices=SUITABILITY_CHOICES,
        default='SUITABLE',
        help_text='Manager assessment of candidate suitability.'
    )
    feedback_notes = models.TextField(
        blank=True,
        help_text='Optional notes on skills, punctuality, and operational execution.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Volunteer Feedback'
        verbose_name_plural = 'Volunteer Feedbacks'
        ordering = ['-created_at']

    def clean(self):
        super().clean()
        if hasattr(self, 'volunteer_assignment') and self.volunteer_assignment_id and self.reviewed_by_id:
            event = self.volunteer_assignment.event
            if not can_manage_event(self.reviewed_by, event) and not self.reviewed_by.is_superuser:
                raise ValidationError({
                    'reviewed_by': f'User {self.reviewed_by.username} is not an authorized manager for event "{event.title}".'
                })

            if self.volunteer_assignment.status not in ['COMPLETED', 'CONFIRMED', 'ASSIGNED']:
                raise ValidationError({
                    'volunteer_assignment': f'Cannot submit feedback for an assignment with status "{self.volunteer_assignment.get_status_display()}".'
                })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.volunteer_assignment.volunteer.username} in {self.volunteer_assignment.event.title} -> {self.get_suitability_display()}"


class MLModelMetadata(models.Model):
    """
    Tracks ML model training metadata, evaluation metrics, and active recommendation mode.
    """
    model_name = models.CharField(max_length=100, default='volunteer_decision_tree')
    is_trained = models.BooleanField(default=False)
    trained_at = models.DateTimeField(null=True, blank=True)
    sample_count = models.PositiveIntegerField(default=0)
    suitable_count = models.PositiveIntegerField(default=0)
    not_suitable_count = models.PositiveIntegerField(default=0)
    accuracy = models.FloatField(null=True, blank=True)
    f1_score = models.FloatField(null=True, blank=True)
    status_message = models.CharField(
        max_length=255,
        default='Awaiting sufficient manager feedback data (using rule-based fallback).'
    )

    class Meta:
        verbose_name = 'ML Model Metadata'
        verbose_name_plural = 'ML Model Metadata'

    @classmethod
    def get_current(cls):
        obj, _ = cls.objects.get_or_create(model_name='volunteer_decision_tree')
        return obj

    def __str__(self):
        mode = "ML Decision Tree" if self.is_trained else "Rule-based Fallback"
        return f"{self.model_name} [{mode}] - Samples: {self.sample_count}"
