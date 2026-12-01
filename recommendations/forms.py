"""
Forms for the ML-based Volunteer Recommendation System in EventGrid.
"""
from django import forms
from .models import VolunteerFeedback


class RecommendationQueryForm(forms.Form):
    """
    Form for Event Managers to specify the operational role and number of volunteers needed.
    """
    required_role = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Technical Volunteer, Stage Coordinator, Registration Desk'
        }),
        help_text='Operational title or skill set required.'
    )
    quantity = forms.IntegerField(
        min_value=1,
        initial=5,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': 1,
            'max': 50
        }),
        help_text='Number of suitable candidates to identify.'
    )


class VolunteerFeedbackForm(forms.ModelForm):
    """
    Form for Event Managers to submit suitability evaluations following volunteer duty.
    """
    class Meta:
        model = VolunteerFeedback
        fields = ['suitability', 'feedback_notes']
        widgets = {
            'suitability': forms.Select(attrs={'class': 'form-select'}),
            'feedback_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Provide specific comments on volunteer punctuality, technical skill, and coordination...'
            }),
        }
