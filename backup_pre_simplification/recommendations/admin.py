"""
Django Admin registration for the ML-based Volunteer Recommendation System.
"""
from django.contrib import admin
from .models import VolunteerFeedback, MLModelMetadata


@admin.register(VolunteerFeedback)
class VolunteerFeedbackAdmin(admin.ModelAdmin):
    list_display = ('volunteer_assignment', 'suitability', 'reviewed_by', 'created_at')
    search_fields = (
        'volunteer_assignment__volunteer__username',
        'volunteer_assignment__event__title',
        'volunteer_assignment__assigned_role',
        'feedback_notes'
    )
    list_filter = ('suitability', 'created_at', 'volunteer_assignment__event__organization')
    autocomplete_fields = ['volunteer_assignment', 'reviewed_by']


@admin.register(MLModelMetadata)
class MLModelMetadataAdmin(admin.ModelAdmin):
    list_display = ('model_name', 'is_trained', 'sample_count', 'accuracy', 'f1_score', 'trained_at')
    readonly_fields = ('model_name', 'is_trained', 'sample_count', 'suitable_count', 'not_suitable_count', 'accuracy', 'f1_score', 'trained_at', 'status_message')
