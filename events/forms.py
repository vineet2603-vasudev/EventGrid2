"""
Forms for the Event Management Module in EventGrid.
Simplified, beginner-friendly forms for Event creation/editing,
Participant Registration, and Event Announcements/Updates.
"""
from django import forms
from django.db.models import Q
from accounts.permissions import is_admin_user
from .models import Event, EventRegistration, EventUpdate


class EventForm(forms.ModelForm):
    """
    Form for creating and editing Events.
    Captures: Title, Description, Category, Venue, Dates, Times, Capacity, Deadline, and Status.
    """
    class Meta:
        model = Event
        fields = [
            'title',
            'description',
            'category',
            'venue',
            'start_date',
            'end_date',
            'start_time',
            'end_time',
            'max_participants',
            'registration_deadline',
            'cover_image',
            'status',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. National Tech Summit 2026'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Event agenda, guidelines, and rules'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'venue': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Main Auditorium or Online'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'max_participants': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Capacity limit (leave empty for unlimited)'}),
            'registration_deadline': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}),
            'cover_image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

class EventRegistrationForm(forms.ModelForm):
    """
    Form for a student to register for an event.
    """
    class Meta:
        model = EventRegistration
        fields = ['notes']
        widgets = {
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional remarks, dietary preferences, or participant questions.',
            }),
        }


class EventUpdateForm(forms.ModelForm):
    """
    Form for Managers and Admins to publish event announcements and updates.
    """
    class Meta:
        model = EventUpdate
        fields = ['title', 'event', 'content']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Announcement Headline (e.g., Venue Change, Schedule Extension, Welcome Note)'
            }),
            'event': forms.Select(attrs={'class': 'form-select'}),
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'Write your announcement details and guidelines here...'
            }),
        }

    def __init__(self, *args, user=None, fixed_event=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['event'].required = False
        self.fields['event'].empty_label = 'General Announcement (All Campus / Website)'

        if user and not is_admin_user(user):
            self.fields['event'].queryset = Event.objects.filter(
                Q(created_by=user) | Q(created_by__isnull=True)
            ).order_by('-start_date')
        else:
            self.fields['event'].queryset = Event.objects.all().order_by('-start_date')

        if fixed_event:
            self.fields['event'].initial = fixed_event
            self.fields['event'].widget = forms.HiddenInput()
