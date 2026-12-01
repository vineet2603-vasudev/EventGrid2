"""
Forms for the Event Management Module in EventGrid.
Provides model forms for Event creation/editing and Participant Registration.
"""
from django import forms
from django.core.exceptions import ValidationError
from organizations.models import Organization, Department, Club, Membership
from .models import Event, EventRegistration


class EventForm(forms.ModelForm):
    """
    Form for creating and editing Events and Sub-events.
    Dynamically filters organization, club, department, and parent-event choices based on permissions.
    """
    class Meta:
        model = Event
        fields = [
            'organization',
            'parent_event',
            'organizer_club',
            'department',
            'title',
            'description',
            'category',
            'venue',
            'start_date',
            'end_date',
            'start_time',
            'end_time',
            'registration_start',
            'registration_deadline',
            'max_participants',
            'registration_required',
            'visibility',
            'status',
        ]
        widgets = {
            'organization': forms.Select(attrs={'class': 'form-select'}),
            'parent_event': forms.Select(attrs={'class': 'form-select'}),
            'organizer_club': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. FIESTA 2026 or Robo War'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Event description, rules, and schedule'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'venue': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Main Auditorium or Virtual'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'registration_start': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}),
            'registration_deadline': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}),
            'max_participants': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Optional limit (e.g. 100)'}),
            'registration_required': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'visibility': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, user=None, organization=None, parent_event=None, *args, **kwargs):
        self.user = user
        self.preselected_org = organization
        self.preselected_parent = parent_event
        super().__init__(*args, **kwargs)

        # Restrict organizations to those the user has Admin/Manager access to
        if self.user and not self.user.is_superuser:
            allowed_org_ids = Membership.objects.filter(
                user=self.user,
                role__in=['ADMIN', 'MANAGER'],
                is_active=True
            ).values_list('organization_id', flat=True)
            self.fields['organization'].queryset = Organization.objects.filter(id__in=allowed_org_ids)

        # Scoping based on organization
        target_org = self.preselected_org
        if not target_org and self.instance.pk:
            target_org = self.instance.organization
        elif not target_org and 'organization' in self.data:
            try:
                target_org = Organization.objects.get(pk=self.data.get('organization'))
            except (ValueError, Organization.DoesNotExist):
                pass

        if target_org:
            self.fields['organizer_club'].queryset = Club.objects.filter(organization=target_org)
            self.fields['department'].queryset = Department.objects.filter(organization=target_org)
            parent_qs = Event.objects.filter(organization=target_org)
            if self.instance.pk:
                parent_qs = parent_qs.exclude(pk=self.instance.pk)
            self.fields['parent_event'].queryset = parent_qs
            if self.preselected_org:
                self.fields['organization'].initial = self.preselected_org
        else:
            self.fields['organizer_club'].queryset = Club.objects.none()
            self.fields['department'].queryset = Department.objects.none()
            self.fields['parent_event'].queryset = Event.objects.none()

        self.fields['organizer_club'].empty_label = 'None (Central Event)'
        self.fields['department'].empty_label = 'None'
        self.fields['parent_event'].empty_label = 'None (Standalone / Parent Festival)'

        if self.preselected_parent:
            self.fields['parent_event'].initial = self.preselected_parent


class EventRegistrationForm(forms.ModelForm):
    """
    Form allowing participants to confirm registration with optional notes.
    """
    class Meta:
        model = EventRegistration
        fields = ['notes']
        widgets = {
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional comments, specific requirements, or team members...'
            }),
        }
