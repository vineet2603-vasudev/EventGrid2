"""
Django Admin registration for the Operations (Volunteer, Team & Task Management) module.
"""
from django.contrib import admin
from .models import (
    VolunteerApplication,
    VolunteerAvailability,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
    Attendance,
)


@admin.register(VolunteerApplication)
class VolunteerApplicationAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'event', 'preferred_role', 'status', 'applied_at', 'reviewed_by')
    search_fields = ('volunteer__username', 'volunteer__email', 'event__title', 'preferred_role', 'skills')
    list_filter = ('status', 'applied_at', 'event__organization')
    autocomplete_fields = ['volunteer', 'event', 'reviewed_by']


@admin.register(VolunteerAvailability)
class VolunteerAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'date', 'start_time', 'end_time', 'availability_status')
    search_fields = ('volunteer__username', 'notes')
    list_filter = ('availability_status', 'date')
    autocomplete_fields = ['volunteer']


@admin.register(VolunteerAssignment)
class VolunteerAssignmentAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'event', 'assigned_role', 'start_date', 'status', 'assigned_by')
    search_fields = ('volunteer__username', 'event__title', 'assigned_role')
    list_filter = ('status', 'start_date', 'event__organization')
    autocomplete_fields = ['volunteer', 'event', 'assigned_by']


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'event', 'team_lead', 'is_active', 'created_at')
    search_fields = ('name', 'event__title', 'team_lead__username', 'description')
    list_filter = ('is_active', 'event__organization', 'created_at')
    autocomplete_fields = ['event', 'team_lead']


@admin.register(TeamMembership)
class TeamMembershipAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'team', 'role', 'is_active', 'joined_at')
    search_fields = ('volunteer__username', 'team__name', 'team__event__title')
    list_filter = ('role', 'is_active', 'team__event')
    autocomplete_fields = ['team', 'volunteer']


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'team', 'event', 'assigned_to', 'priority', 'status', 'due_date', 'completed_at')
    search_fields = ('title', 'team__name', 'event__title', 'assigned_to__username', 'description')
    list_filter = ('status', 'priority', 'due_date', 'team__event')
    autocomplete_fields = ['event', 'team', 'assigned_to', 'assigned_by']


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'event', 'attendance_date', 'check_in_time', 'check_out_time', 'status', 'marked_by')
    search_fields = ('volunteer__username', 'event__title', 'volunteer_assignment__assigned_role', 'correction_reason')
    list_filter = ('status', 'attendance_date', 'event__organization')
    autocomplete_fields = ['event', 'volunteer', 'volunteer_assignment', 'marked_by']


