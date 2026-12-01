"""
Models for the Event Management Module in EventGrid.
Handles core Event lifecycle, parent/sub-event relationships, and participant registrations.
"""
import datetime
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone
class Event(models.Model):
    """
    Represents an event or festival within an Organization.
    Can be a standalone event, a major parent festival (e.g. FIESTA),
    or a specialized sub-event.
    """
    CATEGORY_CHOICES = [
        ('TECHNICAL', 'Technical'),
        ('CULTURAL', 'Cultural'),
        ('SPORTS', 'Sports'),
        ('WORKSHOP', 'Workshop'),
        ('CONFERENCE', 'Conference'),
        ('OTHER', 'Other'),
    ]

    VISIBILITY_CHOICES = [
        ('PUBLIC', 'Public'),
        ('PRIVATE', 'Private'),
    ]

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PUBLISHED', 'Published'),
        ('CANCELLED', 'Cancelled'),
        ('COMPLETED', 'Completed'),
    ]

    parent_event = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sub_events',
        help_text='Optional parent event if this is a sub-event (e.g. FIESTA -> Robo War).'
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_events',
        help_text='The user who created this event record.'
    )

    # Core Event Details
    title = models.CharField(
        max_length=200,
        help_text='Event title or headline.'
    )
    description = models.TextField(
        blank=True,
        help_text='Full event overview, guidelines, and agenda.'
    )
    category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default='OTHER',
        help_text='Category of the event.'
    )
    venue = models.CharField(
        max_length=200,
        help_text='Location, auditorium, lab, or virtual link.'
    )

    # Schedule
    start_date = models.DateField(
        help_text='Event start date.'
    )
    end_date = models.DateField(
        help_text='Event end date.'
    )
    start_time = models.TimeField(
        help_text='Event start time.'
    )
    end_time = models.TimeField(
        help_text='Event end time.'
    )

    # Registration Configuration
    registration_start = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When participant registration opens.'
    )
    registration_deadline = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Deadline after which registrations are closed.'
    )
    max_participants = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Maximum allowed registered participants (leave blank for unlimited).'
    )
    registration_required = models.BooleanField(
        default=True,
        help_text='Whether participants must register to attend.'
    )

    # Visibility & Lifecycle Status
    visibility = models.CharField(
        max_length=30,
        choices=VISIBILITY_CHOICES,
        default='PUBLIC',
        help_text='Public (everyone), Organization Only (members only), or Private.'
    )
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='DRAFT',
        help_text='Draft, Published, Cancelled, or Completed.'
    )
    cover_image = models.FileField(
        upload_to='events/covers/',
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp', 'gif'])],
        help_text='Optional event cover photograph (jpg, jpeg, png, webp, gif).'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Event'
        verbose_name_plural = 'Events'
        ordering = ['start_date', 'start_time']

    def clean(self):
        super().clean()

        # Helper to ensure dates and times are proper objects if passed as strings in tests or code
        start_date = self.start_date
        if isinstance(start_date, str):
            start_date = datetime.date.fromisoformat(start_date)

        end_date = self.end_date
        if isinstance(end_date, str):
            end_date = datetime.date.fromisoformat(end_date)

        start_time = self.start_time
        if isinstance(start_time, str):
            parts = [int(p) for p in start_time.split(':')]
            start_time = datetime.time(*parts)

        end_time = self.end_time
        if isinstance(end_time, str):
            parts = [int(p) for p in end_time.split(':')]
            end_time = datetime.time(*parts)

        # 1. Parent/Sub-event consistency
        if self.parent_event_id:
            if self.pk and self.parent_event_id == self.pk:
                raise ValidationError({'parent_event': 'An event cannot be its own parent event.'})

            # Check circular chain
            curr = self.parent_event
            visited = {self.pk} if self.pk else set()
            while curr:
                if curr.pk in visited:
                    raise ValidationError({'parent_event': 'Circular parent-event relationship detected.'})
                visited.add(curr.pk)
                curr = curr.parent_event

        # 2. Schedule validations
        if start_date and end_date:
            if end_date < start_date:
                raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})

            if end_date == start_date and start_time and end_time:
                if end_time < start_time:
                    raise ValidationError({'end_time': 'End time cannot be earlier than start time on the same date.'})

        # 4. Registration schedule validations
        if self.registration_start and self.registration_deadline:
            if self.registration_deadline < self.registration_start:
                raise ValidationError({
                    'registration_deadline': 'Registration deadline cannot be earlier than registration start.'
                })

        if self.registration_deadline and end_date and end_time:
            end_naive = datetime.datetime.combine(end_date, end_time)
            end_dt = timezone.make_aware(end_naive, timezone.get_current_timezone()) if timezone.is_aware(self.registration_deadline) else end_naive
            if self.registration_deadline > end_dt:
                raise ValidationError({
                    'registration_deadline': 'Registration deadline cannot be later than event conclusion.'
                })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def is_registration_open(self):
        """Helper to determine if registrations are currently accepted."""
        if not self.registration_required or self.status != 'PUBLISHED':
            return False
        now = timezone.now()
        if self.registration_start and now < self.registration_start:
            return False
        if self.registration_deadline and now > self.registration_deadline:
            return False
        if self.max_participants:
            active_count = self.registrations.filter(status='REGISTERED').count()
            if active_count >= self.max_participants:
                return False
        return True

    @property
    def active_registrations_count(self):
        return self.registrations.filter(status='REGISTERED').count()

    @property
    def cover_image_url(self):
        """Returns the uploaded cover image URL or a category-curated high-res event photograph fallback."""
        if self.cover_image:
            try:
                return self.cover_image.url
            except Exception:
                pass
        category_defaults = {
            'TECHNICAL': 'https://images.unsplash.com/photo-1504384308090-c894fdcc538d?auto=format&fit=crop&w=1000&q=80',
            'CULTURAL': 'https://images.unsplash.com/photo-1514525253161-7a46d19cd819?auto=format&fit=crop&w=1000&q=80',
            'SPORTS': 'https://images.unsplash.com/photo-1461896836934-ffe607ba8211?auto=format&fit=crop&w=1000&q=80',
            'WORKSHOP': 'https://images.unsplash.com/photo-1485827404703-89b55fcc595e?auto=format&fit=crop&w=1000&q=80',
            'CONFERENCE': 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?auto=format&fit=crop&w=1000&q=80',
        }
        return category_defaults.get(self.category, 'https://images.unsplash.com/photo-1523580494863-6f3031224c94?auto=format&fit=crop&w=1000&q=80')

    def __str__(self):
        return self.title


class EventRegistration(models.Model):
    """
    Participant registration for an Event.
    Enforces uniqueness, capacity limits, and cancellation handling.
    """
    STATUS_CHOICES = [
        ('REGISTERED', 'Registered'),
        ('CANCELLED', 'Cancelled'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='registrations',
        help_text='The event registered for.'
    )
    participant = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='event_registrations',
        help_text='The user participating in the event.'
    )
    registered_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the registration was created.'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='REGISTERED',
        help_text='Current registration status.'
    )
    notes = models.TextField(
        blank=True,
        help_text='Optional remarks, dietary needs, or participant questions.'
    )

    class Meta:
        verbose_name = 'Event Registration'
        verbose_name_plural = 'Event Registrations'
        unique_together = ('event', 'participant')
        ordering = ['-registered_at']

    def clean(self):
        super().clean()
        if self.status == 'REGISTERED':
            # Safely check whether event is associated
            event = None
            try:
                event = self.event
            except Exception:
                event = None

            if event:
                # Check event status
                if event.status != 'PUBLISHED':
                    raise ValidationError(f'Cannot register for an event with status "{event.get_status_display()}".')

                now = timezone.now()
                # Check registration deadlines
                if event.registration_deadline and now > event.registration_deadline:
                    raise ValidationError('The registration deadline for this event has passed.')

                if event.registration_start and now < event.registration_start:
                    raise ValidationError('Registration for this event has not opened yet.')

                # Check capacity if this is a newly active registration
                if event.max_participants:
                    existing = event.registrations.filter(status='REGISTERED')
                    if self.pk:
                        existing = existing.exclude(pk=self.pk)
                    if existing.count() >= event.max_participants:
                        raise ValidationError('This event has reached its maximum participant limit.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.participant.username} -> {self.event.title} ({self.get_status_display()})"


class EventUpdate(models.Model):
    """
    Announcements and operational updates published for an event or campus-wide by Managers or Admins.
    Viewable by attendees, volunteers, and visitors.
    """
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='updates',
        help_text='Optional event this update belongs to (leave empty for general campus announcement).'
    )
    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='event_updates',
        help_text='Manager or Admin who posted this update.'
    )
    title = models.CharField(
        max_length=200,
        help_text='Headline or subject of the update.'
    )
    content = models.TextField(
        help_text='Detailed information or announcement.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Event Update'
        verbose_name_plural = 'Event Updates'
        ordering = ['-created_at']

    def __str__(self):
        if self.event:
            return f"[{self.event.title}] {self.title}"
        return f"[General] {self.title}"

