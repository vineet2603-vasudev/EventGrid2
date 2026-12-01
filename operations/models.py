"""
Models for the Volunteer Management Module in EventGrid.
Implements VolunteerApplication, VolunteerAvailability, and VolunteerAssignment with conflict validation.
"""
import datetime
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone
from events.models import Event


class VolunteerApplication(models.Model):
    """
    Application submitted by an authenticated user to volunteer for a specific Event.
    Requires manager review before the volunteer can be assigned roles.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('WITHDRAWN', 'Withdrawn'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='volunteer_applications',
        help_text='The event for which the volunteer is applying.'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='volunteer_applications',
        help_text='The user applying to volunteer.'
    )
    skills = models.TextField(
        help_text='Relevant skills (e.g. Stage Management, AV Tech, Crowd Coordination, First Aid).'
    )
    experience = models.TextField(
        blank=True,
        help_text='Optional past volunteering or event operations experience.'
    )
    preferred_role = models.CharField(
        max_length=100,
        help_text='Desired operational role (e.g. Registration Desk, Hospitality, Ushering, Tech Team).'
    )
    availability_notes = models.TextField(
        blank=True,
        help_text='Specific time slots or scheduling preferences.'
    )
    applied_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Timestamp when the application was submitted.'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
        help_text='Current review status of the application.'
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_volunteer_applications',
        help_text='Manager who reviewed the application.'
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Timestamp when the review was conducted.'
    )

    class Meta:
        verbose_name = 'Volunteer Application'
        verbose_name_plural = 'Volunteer Applications'
        ordering = ['-applied_at']

    def clean(self):
        super().clean()
        if hasattr(self, 'event') and self.event_id:
            # Check event status for new applications
            if not self.pk and self.event.status != 'PUBLISHED':
                raise ValidationError(f'Cannot apply to an event with status "{self.event.get_status_display()}".')

            # Check registration deadline if applicable
            if not self.pk and self.event.registration_deadline and timezone.now() > self.event.registration_deadline:
                raise ValidationError('The application deadline for this event has passed.')

            # Prevent duplicate active applications
            if self.status in ['PENDING', 'APPROVED']:
                existing = VolunteerApplication.objects.filter(
                    event=self.event,
                    volunteer=self.volunteer,
                    status__in=['PENDING', 'APPROVED']
                )
                if self.pk:
                    existing = existing.exclude(pk=self.pk)
                if existing.exists():
                    raise ValidationError('You already have an active volunteer application for this event.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.volunteer.username} -> {self.event.title} ({self.get_status_display()})"


class VolunteerAvailability(models.Model):
    """
    Availability records maintained by a volunteer to signal their free and busy slots.
    """
    STATUS_CHOICES = [
        ('AVAILABLE', 'Available'),
        ('UNAVAILABLE', 'Unavailable'),
    ]

    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='availabilities',
        help_text='The volunteer.'
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='volunteer_availabilities',
        help_text='Optional specific event this availability relates to.'
    )
    date = models.DateField(
        help_text='The calendar date of availability.'
    )
    start_time = models.TimeField(
        help_text='Window start time.'
    )
    end_time = models.TimeField(
        help_text='Window end time.'
    )
    availability_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='AVAILABLE',
        help_text='Whether available or explicitly unavailable.'
    )
    notes = models.TextField(
        blank=True,
        help_text='Optional remarks (e.g. Free after 2 PM classes).'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Volunteer Availability'
        verbose_name_plural = 'Volunteer Availabilities'
        ordering = ['date', 'start_time']

    def clean(self):
        super().clean()
        start = self.start_time
        if isinstance(start, str):
            parts = [int(p) for p in start.split(':')]
            start = datetime.time(*parts)

        end = self.end_time
        if isinstance(end, str):
            parts = [int(p) for p in end.split(':')]
            end = datetime.time(*parts)

        date_val = self.date
        if isinstance(date_val, str):
            date_val = datetime.date.fromisoformat(date_val)

        if start and end and end <= start:
            raise ValidationError({'end_time': 'End time must be later than start time.'})

        # Overlapping availability check for same volunteer and date
        if self.volunteer_id and date_val and start and end:
            existing = VolunteerAvailability.objects.filter(
                volunteer_id=self.volunteer_id,
                date=date_val
            )
            if self.pk:
                existing = existing.exclude(pk=self.pk)

            for other in existing:
                # Interval overlap: max(start, other.start) < min(end, other.end)
                if not (end <= other.start_time or start >= other.end_time):
                    raise ValidationError(
                        f'Conflicting availability slot exists on {date_val} from {other.start_time.strftime("%H:%M")} to {other.end_time.strftime("%H:%M")}.'
                    )

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.volunteer.username} - {self.date} ({self.start_time.strftime('%H:%M')} to {self.end_time.strftime('%H:%M')}): {self.get_availability_status_display()}"


class VolunteerAssignment(models.Model):
    """
    Official task or role assignment for an approved volunteer in an event.
    Enforces server-side time conflict prevention so volunteers cannot be assigned to overlapping shifts.
    """
    STATUS_CHOICES = [
        ('ASSIGNED', 'Assigned'),
        ('CONFIRMED', 'Confirmed'),
        ('DECLINED', 'Declined'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='volunteer_assignments',
        help_text='The event this assignment belongs to.'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='volunteer_assignments',
        help_text='The assigned volunteer.'
    )
    assigned_role = models.CharField(
        max_length=100,
        help_text='Specific role (e.g. Stage Manager, Gate Usher, Sound Engineer, Registration Lead).'
    )
    reporting_instructions = models.TextField(
        blank=True,
        help_text='Reporting location, time, and instructions.'
    )
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='assigned_volunteers',
        help_text='The event manager who created this assignment.'
    )
    start_date = models.DateField(help_text='Assignment start date.')
    end_date = models.DateField(help_text='Assignment end date.')
    start_time = models.TimeField(help_text='Assignment start time.')
    end_time = models.TimeField(help_text='Assignment end time.')
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='ASSIGNED',
        help_text='Current assignment status.'
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Volunteer Assignment'
        verbose_name_plural = 'Volunteer Assignments'
        unique_together = ('event', 'volunteer')
        ordering = ['start_date', 'start_time']

    def clean(self):
        super().clean()

        # Parse string dates/times if provided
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

        if start_date and end_date:
            if end_date < start_date:
                raise ValidationError({'end_date': 'Assignment end date cannot be earlier than start date.'})
            if end_date == start_date and start_time and end_time:
                if end_time <= start_time:
                    raise ValidationError({'end_time': 'Assignment end time must be later than start time on the same date.'})

        # Conflict validation: Overlapping active/confirmed assignments for the same volunteer
        if self.volunteer_id and self.status in ['ASSIGNED', 'CONFIRMED'] and start_date and end_date and start_time and end_time:
            new_start_dt = datetime.datetime.combine(start_date, start_time)
            new_end_dt = datetime.datetime.combine(end_date, end_time)

            active_assignments = VolunteerAssignment.objects.filter(
                volunteer_id=self.volunteer_id,
                status__in=['ASSIGNED', 'CONFIRMED']
            )
            if self.pk:
                active_assignments = active_assignments.exclude(pk=self.pk)

            for other in active_assignments:
                other_start_dt = datetime.datetime.combine(other.start_date, other.start_time)
                other_end_dt = datetime.datetime.combine(other.end_date, other.end_time)

                # Overlap condition: start1 < end2 and start2 < end1
                if new_start_dt < other_end_dt and other_start_dt < new_end_dt:
                    raise ValidationError(
                        f'Schedule Conflict: {self.volunteer.username} already has an active assignment '
                        f'("{other.assigned_role}" for {other.event.title}) from {other_start_dt.strftime("%b %d, %H:%M")} '
                        f'to {other_end_dt.strftime("%b %d, %H:%M")}.'
                    )

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.volunteer.username} -> {self.assigned_role} at {self.event.title} ({self.get_status_display()})"


class Team(models.Model):
    """
    Operational sub-unit or functional team for an event (e.g. Stage Team, Tech Team, Security, Hospitality).
    Every team belongs to an event and must have a unique name within that event.
    """
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='teams',
        help_text='The event this operational team belongs to.'
    )
    name = models.CharField(
        max_length=150,
        help_text='Name of the operational team.'
    )
    description = models.TextField(
        blank=True,
        help_text='Team purpose, responsibilities, and operational scope.'
    )
    team_lead = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='led_teams',
        help_text='Volunteer leading this team.'
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Whether the team is currently active.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Team'
        verbose_name_plural = 'Teams'
        unique_together = ('event', 'name')
        ordering = ['event', 'name']

    def clean(self):
        super().clean()
        if hasattr(self, 'event') and self.event_id and self.name:
            existing = Team.objects.filter(event_id=self.event_id, name__iexact=self.name.strip())
            if self.pk:
                existing = existing.exclude(pk=self.pk)
            if existing.exists():
                raise ValidationError({'name': f'A team named "{self.name}" already exists for this event.'})

        if self.team_lead and self.event_id:
            # Check team lead has an active assignment for this event
            has_assignment = VolunteerAssignment.objects.filter(
                event_id=self.event_id,
                volunteer=self.team_lead,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).exists()
            if not has_assignment:
                raise ValidationError({
                    'team_lead': f'{self.team_lead.username} must have an active assignment for this event before being designated as Team Lead.'
                })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        if self.team_lead:
            # Ensure TeamMembership exists with role='TEAM_LEAD'
            membership, created = TeamMembership.objects.get_or_create(
                team=self,
                volunteer=self.team_lead,
                defaults={'role': 'TEAM_LEAD', 'is_active': True}
            )
            if not created and (membership.role != 'TEAM_LEAD' or not membership.is_active):
                membership.role = 'TEAM_LEAD'
                membership.is_active = True
                membership.save()

    def __str__(self):
        return f"{self.name} ({self.event.title})"


class TeamMembership(models.Model):
    """
    Associates a volunteer with an operational team within an event.
    Requires an active VolunteerAssignment for the same event.
    """
    ROLE_CHOICES = [
        ('TEAM_LEAD', 'Team Lead'),
        ('TEAM_MEMBER', 'Team Member'),
    ]

    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='memberships',
        help_text='The operational team.'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='team_memberships',
        help_text='The volunteer member.'
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='TEAM_MEMBER',
        help_text='Role in this specific team.'
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(
        default=True,
        help_text='Whether membership in this team is active.'
    )

    class Meta:
        verbose_name = 'Team Membership'
        verbose_name_plural = 'Team Memberships'
        ordering = ['team', '-joined_at']

    def clean(self):
        super().clean()
        if hasattr(self, 'team') and self.team_id and self.volunteer_id:
            # 1. Volunteer must have an active assignment for the same event
            has_assignment = VolunteerAssignment.objects.filter(
                event=self.team.event,
                volunteer_id=self.volunteer_id,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).exists()
            if not has_assignment:
                raise ValidationError({
                    'volunteer': f'{self.volunteer.username} must have an active assignment for {self.team.event.title} before joining this team.'
                })

            # 2. Prevent duplicate active membership in the same team
            if self.is_active:
                existing = TeamMembership.objects.filter(
                    team_id=self.team_id,
                    volunteer_id=self.volunteer_id,
                    is_active=True
                )
                if self.pk:
                    existing = existing.exclude(pk=self.pk)
                if existing.exists():
                    raise ValidationError(f'{self.volunteer.username} is already an active member of this team.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.volunteer.username} - {self.get_role_display()} in {self.team.name}"


class Task(models.Model):
    """
    Action item or operational duty assigned to a team member within an event.
    Enforces that the task belongs to the event and team, and can only be assigned
    to an active member of that team.
    """
    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('URGENT', 'Urgent'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('BLOCKED', 'Blocked'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='tasks',
        help_text='The event this task is created for.'
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='tasks',
        help_text='The team responsible for this task.'
    )
    title = models.CharField(
        max_length=200,
        help_text='Brief title describing the task.'
    )
    description = models.TextField(
        blank=True,
        help_text='Detailed instructions and deliverables.'
    )
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tasks',
        help_text='Active team member assigned to execute this task.'
    )
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='delegated_tasks',
        help_text='Manager or Team Lead who created and delegated this task.'
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default='MEDIUM',
        help_text='Task priority level.'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
        help_text='Current progress status.'
    )
    due_date = models.DateField(
        null=True,
        blank=True,
        help_text='Optional target completion date.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Timestamp when the task was marked as Completed.'
    )

    class Meta:
        verbose_name = 'Task'
        verbose_name_plural = 'Tasks'
        ordering = ['-priority', 'due_date', '-created_at']

    def clean(self):
        super().clean()

        # 1. Team must belong to the selected event
        if hasattr(self, 'team') and self.team_id and self.event_id:
            if self.team.event_id != self.event_id:
                raise ValidationError({'team': 'The selected team does not belong to the selected event.'})

        # 2. Assigned volunteer must be an active member of this team
        if self.assigned_to_id and hasattr(self, 'team') and self.team_id:
            is_team_member = TeamMembership.objects.filter(
                team_id=self.team_id,
                volunteer_id=self.assigned_to_id,
                is_active=True
            ).exists()
            if not is_team_member:
                raise ValidationError({
                    'assigned_to': f'{self.assigned_to.username} is not an active member of team "{self.team.name}".'
                })

        # 3. Handle completion timestamp consistently
        if self.status == 'COMPLETED':
            if not self.completed_at:
                self.completed_at = timezone.now()
        else:
            # Reopened tasks have their completed_at reset
            self.completed_at = None

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        assignee = self.assigned_to.username if self.assigned_to else "Unassigned"
        return f"[{self.team.name}] {self.title} -> {assignee} ({self.get_status_display()})"


# ==============================================================================
# Attendance Management Constants & Model
# ==============================================================================

# Configurable check-in buffer: allows check-in 30 minutes before scheduled start time
ATTENDANCE_CHECKIN_EARLY_MINUTES = 30


class Attendance(models.Model):
    """
    Tracks daily attendance, check-in, check-out, and verification for volunteer assignments.
    Follows status lifecycle: Not Marked -> Present / Late / Absent.
    """
    STATUS_CHOICES = [
        ('NOT_MARKED', 'Not Marked'),
        ('PRESENT', 'Present'),
        ('ABSENT', 'Absent'),
        ('LATE', 'Late'),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        help_text='Event for which attendance is recorded.'
    )
    volunteer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        help_text='Volunteer whose attendance is recorded.'
    )
    volunteer_assignment = models.ForeignKey(
        VolunteerAssignment,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        help_text='Specific active assignment associated with this attendance.'
    )
    attendance_date = models.DateField(
        help_text='Date of the operational duty.'
    )
    check_in_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Exact timestamp when volunteer checked in.'
    )
    check_out_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Exact timestamp when volunteer checked out.'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='NOT_MARKED',
        help_text='Attendance status.'
    )
    marked_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendances',
        help_text='Manager who created or manually corrected this record.'
    )
    correction_reason = models.TextField(
        blank=True,
        help_text='Mandatory explanation if record was manually corrected by a manager.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Attendance'
        verbose_name_plural = 'Attendance Records'
        unique_together = ('volunteer_assignment', 'attendance_date')
        ordering = ['-attendance_date', 'event', 'volunteer']

    def clean(self):
        super().clean()

        if hasattr(self, 'volunteer_assignment') and self.volunteer_assignment_id:
            # 1. Validate assignment belongs to the selected event
            if hasattr(self, 'event') and self.event_id:
                if self.volunteer_assignment.event_id != self.event_id:
                    raise ValidationError({
                        'volunteer_assignment': 'The volunteer assignment does not belong to the selected event.'
                    })

            # 2. Validate assignment belongs to the selected volunteer
            if self.volunteer_id:
                if self.volunteer_assignment.volunteer_id != self.volunteer_id:
                    raise ValidationError({
                        'volunteer_assignment': 'The volunteer assignment does not belong to the selected volunteer.'
                    })

            # 3. Only active assignments can have attendance recorded
            if self.volunteer_assignment.status not in ['ASSIGNED', 'CONFIRMED', 'COMPLETED']:
                raise ValidationError({
                    'volunteer_assignment': f'Cannot record attendance for an assignment with status "{self.volunteer_assignment.get_status_display()}".'
                })

        # 4. Check-out validation
        if self.check_out_time and not self.check_in_time:
            raise ValidationError({
                'check_out_time': 'A volunteer cannot check out without an existing check-in.'
            })

        if self.check_in_time and self.check_out_time:
            if self.check_out_time <= self.check_in_time:
                raise ValidationError({
                    'check_out_time': 'Check-out time must be after check-in time.'
                })

        # 5. Mandatory correction reason if marked/corrected by a manager
        if self.marked_by and not self.correction_reason.strip():
            raise ValidationError({
                'correction_reason': 'A correction reason is mandatory when an attendance record is manually adjusted by a manager.'
            })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def punch_in(self):
        """Record check-in time and update status to PRESENT."""
        self.check_in_time = timezone.now()
        self.status = 'PRESENT'
        self.save()

    def punch_out(self):
        """Record check-out time."""
        self.check_out_time = timezone.now()
        self.save()

    @property
    def is_within_event_window(self):
        """Check whether current date falls within the permitted event schedule window."""
        today = timezone.now().date()
        ev = self.event
        if ev.start_date and ev.end_date:
            return ev.start_date <= today <= ev.end_date
        elif ev.start_date:
            return today == ev.start_date
        return True

    def __str__(self):
        return f"{self.volunteer.username} - {self.event.title} on {self.attendance_date} ({self.get_status_display()})"

