"""
Forms for the Volunteer and Operations Management Module in EventGrid.
Handles volunteer availability, assignment creation/editing, and attendance correction.
"""
from django import forms
from django.contrib.auth.models import User
from django.db.models import Q
from .models import (
    VolunteerAvailability,
    VolunteerAssignment,
    Attendance,
)
from events.models import Event


class VolunteerAvailabilityForm(forms.ModelForm):
    """
    Form allowing volunteers to mark their availability slots.
    """
    class Meta:
        model = VolunteerAvailability
        fields = ['event', 'date', 'start_time', 'end_time', 'availability_status', 'notes']
        widgets = {
            'event': forms.Select(attrs={'class': 'form-select'}),
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'availability_status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Optional notes (e.g., free after 2 PM, available for morning shift)...'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['event'].required = False
        self.fields['event'].empty_label = 'General Availability (Any Event)'
        self.fields['event'].queryset = Event.objects.filter(status__in=['PUBLISHED', 'DRAFT']).order_by('-start_date')


class VolunteerAssignmentForm(forms.ModelForm):
    """
    Form used by Managers and Admins to assign a volunteer to an event.
    """
    class Meta:
        model = VolunteerAssignment
        fields = ['volunteer', 'assigned_role', 'reporting_instructions', 'start_date', 'end_date', 'start_time', 'end_time']
        widgets = {
            'volunteer': forms.Select(attrs={'class': 'form-select'}),
            'assigned_role': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Stage Coordinator, Registration Desk, Tech Crew, Hospitality'
            }),
            'reporting_instructions': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Report at Main Hall Gate B at 8:30 AM in formal attire with ID badge.'
            }),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def __init__(self, event=None, preselected_volunteer=None, *args, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)

        # Select all users whose role is VOLUNTEER or who have a VolunteerProfile
        volunteer_users = User.objects.filter(
            Q(profile__role='VOLUNTEER') | Q(volunteer_profile__isnull=False)
        ).distinct().order_by('username')
        self.fields['volunteer'].queryset = volunteer_users
        self.fields['volunteer'].label_from_instance = lambda u: f"{u.get_full_name() or u.username} ({getattr(getattr(u, 'volunteer_profile', None), 'volunteer_id', 'VOL')})"

        if self.event and not self.instance.pk:
            self.fields['start_date'].initial = self.event.start_date
            self.fields['end_date'].initial = self.event.end_date
            self.fields['start_time'].initial = self.event.start_time
            self.fields['end_time'].initial = self.event.end_time

        if preselected_volunteer:
            self.fields['volunteer'].initial = preselected_volunteer


class AttendanceCorrectionForm(forms.ModelForm):
    """
    Form for authorized event managers and admins to manually adjust an attendance record.
    A correction reason is mandatory.
    """
    class Meta:
        model = Attendance
        fields = ['status', 'check_in_time', 'check_out_time', 'correction_reason']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'check_in_time': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'check_out_time': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'correction_reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Mandatory justification for this attendance correction (e.g. verified on-site check-in)...'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ['check_in_time', 'check_out_time']:
            self.fields[field].input_formats = [
                '%Y-%m-%dT%H:%M',
                '%Y-%m-%dT%H:%M:%S',
                '%Y-%m-%d %H:%M:%S',
                '%Y-%m-%d %H:%M',
            ]

    def clean_correction_reason(self):
        reason = self.cleaned_data.get('correction_reason', '').strip()
        if not reason:
            raise forms.ValidationError('A correction reason is mandatory when modifying attendance records.')
        return reason
