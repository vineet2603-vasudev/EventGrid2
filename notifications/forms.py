"""
Forms for the Notification & Incident Management Module in EventGrid.
"""
from django import forms
from django.contrib.auth.models import User
from operations.models import Team, TeamMembership, VolunteerAssignment
from .models import Incident, IncidentAssignment, ManpowerRequest, ManpowerResponse


class IncidentReportForm(forms.ModelForm):
    """
    Form for volunteers, staff, or attendees to report an operational incident.
    """
    class Meta:
        model = Incident
        fields = ['title', 'category', 'location_zone', 'priority', 'description']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Brief summary (e.g. Projector HDMI Failure, Spill near Stall 3)'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'location_zone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Auditorium Stage Right, Gate 1 Checkpoint'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Provide clear details, hazards, and current impact...'}),
        }


class IncidentAssignmentForm(forms.ModelForm):
    """
    Form for Event Managers to assign an incident to a specialized team and/or volunteer responder.
    """
    class Meta:
        model = Incident
        fields = ['assigned_team', 'assigned_to']
        widgets = {
            'assigned_team': forms.Select(attrs={'class': 'form-select'}),
            'assigned_to': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, incident=None, *args, **kwargs):
        self.incident = incident
        super().__init__(*args, **kwargs)
        if self.incident:
            event = self.incident.event
            # Teams belonging to this event
            self.fields['assigned_team'].queryset = event.teams.filter(is_active=True)
            self.fields['assigned_team'].empty_label = 'Select Operational Team (Optional)'

            # Eligible volunteers for this event (either assigned or team members)
            assigned_user_ids = VolunteerAssignment.objects.filter(
                event=event,
                status__in=['ASSIGNED', 'CONFIRMED']
            ).values_list('volunteer_id', flat=True)

            team_user_ids = TeamMembership.objects.filter(
                team__event=event,
                is_active=True
            ).values_list('volunteer_id', flat=True)

            eligible_ids = set(assigned_user_ids) | set(team_user_ids)
            self.fields['assigned_to'].queryset = User.objects.filter(id__in=eligible_ids)
            self.fields['assigned_to'].empty_label = 'Select Specific Volunteer Responder (Optional)'


class IncidentStatusUpdateForm(forms.ModelForm):
    """
    Form to update the lifecycle status of an incident.
    """
    class Meta:
        model = Incident
        fields = ['status']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, is_manager=False, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # If not manager, hide CLOSED status (only managers can close)
        if not is_manager:
            allowed = [
                ('REPORTED', 'Reported'),
                ('ACKNOWLEDGED', 'Acknowledged'),
                ('IN_PROGRESS', 'In Progress'),
                ('RESOLVED', 'Resolved'),
            ]
            self.fields['status'].choices = allowed


class ManpowerRequestForm(forms.ModelForm):
    """
    Form for Event Managers and Team Leads to request on-demand backup manpower.
    """
    class Meta:
        model = ManpowerRequest
        fields = [
            'team',
            'required_role',
            'location_zone',
            'quantity',
            'reporting_date',
            'reporting_time',
            'end_time',
            'priority',
            'description',
        ]
        widgets = {
            'team': forms.Select(attrs={'class': 'form-select'}),
            'required_role': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Stage Hand, Usher, Tech Assistant'}),
            'location_zone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Stage Backstage, Main Entrance'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'value': 1}),
            'reporting_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'reporting_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Special requirements, dress code, tools needed...'}),
        }

    def __init__(self, event=None, *args, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)
        if self.event:
            self.fields['team'].queryset = self.event.teams.filter(is_active=True)
            self.fields['team'].empty_label = 'Select Requesting Team (Optional)'
