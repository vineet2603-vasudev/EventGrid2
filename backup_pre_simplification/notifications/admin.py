"""
Django Admin registration for the Notification & Incident Management module.
"""
from django.contrib import admin
from .models import (
    Notification,
    Incident,
    IncidentAssignment,
    ManpowerRequest,
    ManpowerResponse,
)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'notification_type', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'recipient__username', 'recipient__email')
    list_filter = ('notification_type', 'is_read', 'created_at')
    autocomplete_fields = ['recipient', 'related_event', 'related_incident', 'related_manpower']


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ('title', 'event', 'category', 'priority', 'status', 'reported_by', 'assigned_team', 'assigned_to', 'created_at')
    search_fields = ('title', 'description', 'location_zone', 'event__title', 'reported_by__username')
    list_filter = ('status', 'priority', 'category', 'event__organization', 'created_at')
    autocomplete_fields = ['event', 'reported_by', 'assigned_team', 'assigned_to']


@admin.register(IncidentAssignment)
class IncidentAssignmentAdmin(admin.ModelAdmin):
    list_display = ('incident', 'volunteer', 'assigned_by', 'status', 'assigned_at', 'responded_at')
    search_fields = ('incident__title', 'volunteer__username', 'assigned_by__username')
    list_filter = ('status', 'assigned_at')
    autocomplete_fields = ['incident', 'volunteer', 'assigned_by']


@admin.register(ManpowerRequest)
class ManpowerRequestAdmin(admin.ModelAdmin):
    list_display = ('required_role', 'event', 'quantity', 'reporting_date', 'reporting_time', 'priority', 'status', 'requested_by')
    search_fields = ('required_role', 'description', 'location_zone', 'event__title', 'requested_by__username')
    list_filter = ('status', 'priority', 'reporting_date', 'event__organization')
    autocomplete_fields = ['event', 'requested_by', 'team']


@admin.register(ManpowerResponse)
class ManpowerResponseAdmin(admin.ModelAdmin):
    list_display = ('request', 'volunteer', 'response_status', 'responded_at', 'confirmed_by', 'created_at')
    search_fields = ('request__required_role', 'volunteer__username', 'request__event__title')
    list_filter = ('response_status', 'created_at')
    autocomplete_fields = ['request', 'volunteer', 'confirmed_by']
