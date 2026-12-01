"""
Forms for the Volunteer Management Module in EventGrid.
Handles volunteer applications, personal availability slots, and manager assignment creation.
"""
from django import forms
from django.contrib.auth.models import User
from .models import (
    VolunteerApplication,
    VolunteerAvailability,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
)


class VolunteerApplicationForm(forms.ModelForm):
    """
    Form allowing users to apply to volunteer for a published event.
    """
    class Meta:
        model = VolunteerApplication
        fields = ['preferred_role', 'skills', 'experience', 'availability_notes']
        widgets = {
            'preferred_role': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Stage Coordinator, Registration Desk, Tech Crew, Hospitality'
            }),
            'skills': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'List key skills (e.g. Sound mixing, public speaking, first aid, crowd management)...'
            }),
            'experience': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional prior event management or volunteer experience...'
            }),
            'availability_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'e.g. Available morning shift, full day, or specific hours...'
            }),
        }


class VolunteerAvailabilityForm(forms.ModelForm):
    """
    Form allowing volunteers to log their date-wise available and unavailable windows.
    """
    class Meta:
        model = VolunteerAvailability
        fields = ['date', 'start_time', 'end_time', 'availability_status', 'notes']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'availability_status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Optional notes (e.g. Free after 2 PM classes)...'
            }),
        }


class VolunteerAssignmentForm(forms.ModelForm):
    """
    Form used by event managers to assign an approved volunteer to a specific role and schedule.
    """
    class Meta:
        model = VolunteerAssignment
        fields = ['volunteer', 'assigned_role', 'start_date', 'end_date', 'start_time', 'end_time']
        widgets = {
            'volunteer': forms.Select(attrs={'class': 'form-select'}),
            'assigned_role': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Stage Manager, Gate Coordinator, A/V Tech'
            }),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def __init__(self, event=None, preselected_volunteer=None, *args, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)

        if self.event:
            # Only users with APPROVED applications for this event can be assigned
            approved_user_ids = VolunteerApplication.objects.filter(
                event=self.event,
                status='APPROVED'
            ).values_list('volunteer_id', flat=True)
            self.fields['volunteer'].queryset = User.objects.filter(id__in=approved_user_ids)

            # Pre-fill event dates/times as defaults if newly creating
            if not self.instance.pk:
                self.fields['start_date'].initial = self.event.start_date
                self.fields['end_date'].initial = self.event.end_date
                self.fields['start_time'].initial = self.event.start_time
                self.fields['end_time'].initial = self.event.end_time

        if preselected_volunteer:
            self.fields['volunteer'].initial = preselected_volunteer


class TeamForm(forms.ModelForm):
    """
    Form for creating and editing operational teams within an event.
    """
    class Meta:
        model = Team
        fields = ['name', 'description', 'team_lead', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Stage Management Team'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Team operational duties...'}),
            'team_lead': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, event=None, *args, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)
        if self.event:
            # Only volunteers with an active assignment in this event can be selected as Team Lead
            assigned_user_ids = VolunteerAssignment.objects.filter(
                event=self.event,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).values_list('volunteer_id', flat=True)
            self.fields['team_lead'].queryset = User.objects.filter(id__in=assigned_user_ids)
            self.fields['team_lead'].empty_label = 'None (Assign Later)'


class TeamMembershipForm(forms.ModelForm):
    """
    Form used by managers to add an approved event volunteer to a team.
    """
    class Meta:
        model = TeamMembership
        fields = ['volunteer', 'role']
        widgets = {
            'volunteer': forms.Select(attrs={'class': 'form-select'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, team=None, *args, **kwargs):
        self.team = team
        super().__init__(*args, **kwargs)
        if self.team:
            # Volunteers with an active assignment for this event who are not already active in this team
            assigned_user_ids = VolunteerAssignment.objects.filter(
                event=self.team.event,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).values_list('volunteer_id', flat=True)

            already_members = self.team.memberships.filter(is_active=True).values_list('volunteer_id', flat=True)
            available_user_ids = set(assigned_user_ids) - set(already_members)
            self.fields['volunteer'].queryset = User.objects.filter(id__in=available_user_ids)


class TaskForm(forms.ModelForm):
    """
    Form for creating and editing tasks delegated to team members.
    """
    class Meta:
        model = Task
        fields = ['title', 'description', 'assigned_to', 'priority', 'status', 'due_date']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Task headline e.g. Sound Check for Main Stage'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Step-by-step task details and requirements...'}),
            'assigned_to': forms.Select(attrs={'class': 'form-select'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'due_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def __init__(self, team=None, *args, **kwargs):
        self.team = team
        super().__init__(*args, **kwargs)
        if self.team:
            # Only active members of this team can be assigned tasks
            member_user_ids = self.team.memberships.filter(is_active=True).values_list('volunteer_id', flat=True)
            self.fields['assigned_to'].queryset = User.objects.filter(id__in=member_user_ids)
            self.fields['assigned_to'].empty_label = 'Unassigned'


class TaskStatusUpdateForm(forms.ModelForm):
    """
    Simplified form for volunteers to update the status of their assigned tasks.
    """
    class Meta:
        model = Task
        fields = ['status']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
        }


class AttendanceCorrectionForm(forms.ModelForm):
    """
    Form for authorized event managers to correct or override an attendance record.
    Correction reason is mandatory.
    """
    class Meta:
        from .models import Attendance
        model = Attendance
        fields = ['status', 'check_in_time', 'check_out_time', 'correction_reason']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'check_in_time': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'check_out_time': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'correction_reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Mandatory justification for this attendance adjustment...'
            }),
        }

    def clean_correction_reason(self):
        reason = self.cleaned_data.get('correction_reason', '').strip()
        if not reason:
            raise forms.ValidationError('A correction reason is required to submit manual attendance changes.')
        return reason


