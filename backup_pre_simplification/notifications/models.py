"""
Models for the Notification & Incident Management Module in EventGrid.
Implements Notification, Incident, IncidentAssignment, ManpowerRequest, and ManpowerResponse.
"""
import datetime
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone
from events.models import Event, EventRegistration
from events.permissions import can_manage_event
from operations.models import Team, TeamMembership, VolunteerAssignment, VolunteerApplication


class Notification(models.Model):
    """
    Database-backed in-app notification delivered to a specific user.
    """
    TYPE_CHOICES = [
        ('INCIDENT', 'Incident'),
        ('MANPOWER', 'Manpower Request'),
        ('ASSIGNMENT', 'Assignment'),
        ('GENERAL', 'General'),
    ]

    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications',
        help_text='Recipient user for this notification.'
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
        default='GENERAL'
    )
    related_event = models.ForeignKey(
        Event,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications'
    )
    related_incident = models.ForeignKey(
        'Incident',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications'
    )
    related_manpower = models.ForeignKey(
        'ManpowerRequest',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications'
    )
    is_read = models.BooleanField(
        default=False,
        help_text='Whether this notification has been viewed or marked as read.'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
        ordering = ['-created_at']

    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.save(update_fields=['is_read'])

    def __str__(self):
        status = "Read" if self.is_read else "Unread"
        return f"[{self.get_notification_type_display()}] {self.title} -> {self.recipient.username} ({status})"


class Incident(models.Model):
    """
    Operational issue or contingency reported during an event.
    Follows lifecycle: Reported -> Acknowledged -> Assigned -> In Progress -> Resolved -> Closed
    """
    CATEGORY_CHOICES = [
        ('TECHNICAL', 'Technical'),
        ('ELECTRICAL', 'Electrical'),
        ('INTERNET', 'Internet'),
        ('EQUIPMENT', 'Equipment'),
        ('LOGISTICS', 'Logistics'),
        ('SECURITY', 'Security'),
        ('MEDICAL', 'Medical'),
        ('OTHER', 'Other'),
    ]

    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]

    STATUS_CHOICES = [
        ('REPORTED', 'Reported'),
        ('ACKNOWLEDGED', 'Acknowledged'),
        ('ASSIGNED', 'Assigned'),
        ('IN_PROGRESS', 'In Progress'),
        ('RESOLVED', 'Resolved'),
        ('CLOSED', 'Closed'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='incidents',
        help_text='The event during which the incident occurred.'
    )
    reported_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='reported_incidents',
        help_text='User who filed the incident report.'
    )
    assigned_team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_incidents',
        help_text='Operational squad assigned to resolve this issue.'
    )
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_incidents',
        help_text='Specific volunteer responder assigned to address the issue.'
    )
    title = models.CharField(
        max_length=200,
        help_text='Concise summary of the problem.'
    )
    description = models.TextField(
        help_text='Detailed situation report, symptoms, and immediate hazard.'
    )
    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='TECHNICAL'
    )
    location_zone = models.CharField(
        max_length=150,
        help_text='Specific venue location zone (e.g. Auditorium Audio Booth, Registration Desk 2).'
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default='MEDIUM'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='REPORTED'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Timestamp when the incident was marked as Resolved.'
    )

    class Meta:
        verbose_name = 'Incident'
        verbose_name_plural = 'Incidents'
        ordering = ['-created_at']

    def clean(self):
        super().clean()

        if hasattr(self, 'event') and self.event_id and self.reported_by_id:
            # Validate reporter eligibility:
            # Must be an Event Manager / Org Admin, or have an active assignment, or be a confirmed attendee, or a team member.
            is_manager = can_manage_event(self.reported_by, self.event)
            has_assignment = VolunteerAssignment.objects.filter(
                event=self.event,
                volunteer_id=self.reported_by_id,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).exists()
            is_attendee = EventRegistration.objects.filter(
                event=self.event,
                participant_id=self.reported_by_id,
                status='CONFIRMED'
            ).exists()
            is_team_member = TeamMembership.objects.filter(
                team__event=self.event,
                volunteer_id=self.reported_by_id,
                is_active=True
            ).exists()

            if not (is_manager or has_assignment or is_attendee or is_team_member or self.reported_by.is_superuser):
                raise ValidationError({
                    'reported_by': f'User {self.reported_by.username} does not have an eligible relationship with {self.event.title} to report an incident.'
                })

        # Validate team belongs to event
        if hasattr(self, 'assigned_team') and self.assigned_team_id and hasattr(self, 'event') and self.event_id:
            if self.assigned_team.event_id != self.event_id:
                raise ValidationError({
                    'assigned_team': 'The assigned team does not belong to the selected event.'
                })

        # Validate assigned volunteer is eligible for event / team
        if self.assigned_to_id and hasattr(self, 'event') and self.event_id:
            if self.assigned_team_id:
                is_member = TeamMembership.objects.filter(
                    team_id=self.assigned_team_id,
                    volunteer_id=self.assigned_to_id,
                    is_active=True
                ).exists()
                if not is_member:
                    raise ValidationError({
                        'assigned_to': f'{self.assigned_to.username} is not an active member of team "{self.assigned_team.name}".'
                    })
            else:
                has_event_assignment = VolunteerAssignment.objects.filter(
                    event_id=self.event_id,
                    volunteer_id=self.assigned_to_id,
                    status__in=['ASSIGNED', 'CONFIRMED']
                ).exists()
                if not has_event_assignment:
                    raise ValidationError({
                        'assigned_to': f'{self.assigned_to.username} does not have an active assignment for {self.event.title}.'
                    })

        # Track resolution time
        if self.status in ['RESOLVED', 'CLOSED']:
            if not self.resolved_at:
                self.resolved_at = timezone.now()
        else:
            self.resolved_at = None

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.get_priority_display()} - {self.get_status_display()}] {self.title} ({self.location_zone})"


class IncidentAssignment(models.Model):
    """
    Tracks delegation of an incident to a specific volunteer responder.
    Preserves assignment and response history.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('DECLINED', 'Declined'),
        ('COMPLETED', 'Completed'),
    ]

    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE,
        related_name='assignments'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='incident_assignments'
    )
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='delegated_incident_assignments'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Incident Assignment'
        verbose_name_plural = 'Incident Assignments'
        ordering = ['-assigned_at']

    def clean(self):
        super().clean()
        if hasattr(self, 'incident') and self.incident_id and self.volunteer_id:
            # Check volunteer eligibility
            event = self.incident.event
            has_assignment = VolunteerAssignment.objects.filter(
                event=event,
                volunteer_id=self.volunteer_id,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).exists()
            is_team_member = False
            if self.incident.assigned_team_id:
                is_team_member = TeamMembership.objects.filter(
                    team_id=self.incident.assigned_team_id,
                    volunteer_id=self.volunteer_id,
                    is_active=True
                ).exists()

            if not (has_assignment or is_team_member):
                raise ValidationError({
                    'volunteer': f'{self.volunteer.username} is not eligible for assignment in {event.title}.'
                })

            # Prevent multiple concurrent active responders for this incident
            if self.status == 'ACCEPTED':
                other_accepted = IncidentAssignment.objects.filter(
                    incident_id=self.incident_id,
                    status='ACCEPTED'
                )
                if self.pk:
                    other_accepted = other_accepted.exclude(pk=self.pk)
                if other_accepted.exists():
                    raise ValidationError('Another responder has already accepted and is actively resolving this incident.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Incident #{self.incident.id} -> {self.volunteer.username} ({self.get_status_display()})"


class ManpowerRequest(models.Model):
    """
    Operational request broadcast to backup volunteers when extra manpower is needed.
    """
    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]

    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('PARTIALLY_FILLED', 'Partially Filled'),
        ('FILLED', 'Filled'),
        ('CANCELLED', 'Cancelled'),
        ('CLOSED', 'Closed'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='manpower_requests'
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='requested_manpower'
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='manpower_requests'
    )
    required_role = models.CharField(
        max_length=150,
        help_text='Role required (e.g. Stage Hand, Gate Usher, Tech Runner).'
    )
    description = models.TextField(
        blank=True,
        help_text='Detailed requirements and instructions.'
    )
    location_zone = models.CharField(
        max_length=150,
        help_text='Reporting station / location zone.'
    )
    quantity = models.PositiveIntegerField(
        default=1,
        help_text='Number of volunteers needed.'
    )
    reporting_date = models.DateField(
        help_text='Date when manpower is needed.'
    )
    reporting_time = models.TimeField(
        help_text='Time when volunteers should report.'
    )
    end_time = models.TimeField(
        null=True,
        blank=True,
        help_text='Optional estimated end time.'
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default='MEDIUM'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='OPEN'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Manpower Request'
        verbose_name_plural = 'Manpower Requests'
        ordering = ['-created_at']

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({'quantity': 'Quantity must be greater than zero.'})

        if hasattr(self, 'team') and self.team_id and hasattr(self, 'event') and self.event_id:
            if self.team.event_id != self.event_id:
                raise ValidationError({'team': 'The selected team does not belong to this event.'})

        # Ensure reporting_time and end_time are datetime.time
        rep_time = self.reporting_time
        if isinstance(rep_time, str):
            rep_time = datetime.time.fromisoformat(rep_time)

        e_time = self.end_time
        if isinstance(e_time, str):
            e_time = datetime.time.fromisoformat(e_time)

        if rep_time and e_time:
            if e_time <= rep_time:
                raise ValidationError({'end_time': 'End time must be after the reporting time.'})

    def update_status(self):
        """
        Recalculates status based on confirmed volunteer responses.
        """
        if self.status in ['CANCELLED', 'CLOSED']:
            return

        confirmed_count = self.responses.filter(response_status='CONFIRMED').count()
        if confirmed_count >= self.quantity:
            self.status = 'FILLED'
        elif confirmed_count > 0:
            self.status = 'PARTIALLY_FILLED'
        else:
            self.status = 'OPEN'
        self.save(update_fields=['status'])

    def confirmed_count(self):
        return self.responses.filter(response_status='CONFIRMED').count()

    def remaining_positions(self):
        return max(0, self.quantity - self.confirmed_count())

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.required_role} ({self.confirmed_count()}/{self.quantity}) - {self.event.title}"


class ManpowerResponse(models.Model):
    """
    Response from a backup volunteer to an active manpower request.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('DECLINED', 'Declined'),
        ('CONFIRMED', 'Confirmed'),
        ('CANCELLED', 'Cancelled'),
    ]

    request = models.ForeignKey(
        ManpowerRequest,
        on_delete=models.CASCADE,
        related_name='responses'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='manpower_responses'
    )
    response_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='confirmed_manpower_responses'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Manpower Response'
        verbose_name_plural = 'Manpower Responses'
        unique_together = ('request', 'volunteer')
        ordering = ['-created_at']

    def clean(self):
        super().clean()

        # Prevent confirmed responses from exceeding requested quantity
        if self.response_status == 'CONFIRMED' and hasattr(self, 'request') and self.request_id:
            existing_confirmed = self.request.responses.filter(response_status='CONFIRMED')
            if self.pk:
                existing_confirmed = existing_confirmed.exclude(pk=self.pk)
            if existing_confirmed.count() >= self.request.quantity:
                raise ValidationError('Cannot confirm volunteer: all requested positions for this manpower request are already filled.')

            # Check volunteer has no overlapping active assignment
            req = self.request
            rep_time = req.reporting_time
            if isinstance(rep_time, str):
                rep_time = datetime.time.fromisoformat(rep_time)

            end_t = req.end_time or (
                datetime.datetime.combine(req.reporting_date, rep_time) + datetime.timedelta(hours=4)
            ).time()
            if isinstance(end_t, str):
                end_t = datetime.time.fromisoformat(end_t)

            req_start_dt = datetime.datetime.combine(req.reporting_date, rep_time)
            req_end_dt = datetime.datetime.combine(req.reporting_date, end_t)

            active_assignments = VolunteerAssignment.objects.filter(
                volunteer=self.volunteer,
                status__in=['ASSIGNED', 'CONFIRMED']
            )
            for a in active_assignments:
                a_start_dt = datetime.datetime.combine(a.start_date, a.start_time)
                a_end_dt = datetime.datetime.combine(a.end_date, a.end_time)
                if req_start_dt < a_end_dt and a_start_dt < req_end_dt:
                    raise ValidationError(
                        f'Cannot confirm: {self.volunteer.username} already has an active assignment '
                        f'("{a.assigned_role}" in {a.event.title}) from {a_start_dt.strftime("%b %d, %H:%M")} '
                        f'to {a_end_dt.strftime("%b %d, %H:%M")}.'
                    )

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        # Update manpower request status automatically
        if hasattr(self, 'request') and self.request_id:
            self.request.update_status()

    def __str__(self):
        return f"{self.volunteer.username} -> {self.request.required_role} ({self.get_response_status_display()})"
