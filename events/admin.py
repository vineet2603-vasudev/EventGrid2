"""
Django Admin registration for the Events module.
"""
from django.contrib import admin
from .models import Event, EventRegistration


class EventRegistrationInline(admin.TabularInline):
    model = EventRegistration
    extra = 0
    readonly_fields = ('registered_at',)
    autocomplete_fields = ['participant']


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'status', 'start_date', 'visibility')
    search_fields = ('title', 'description', 'venue')
    list_filter = ('status', 'category', 'visibility', 'start_date')
    autocomplete_fields = ['created_by', 'parent_event']
    inlines = [EventRegistrationInline]


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ('event', 'participant', 'status', 'registered_at')
    search_fields = ('event__title', 'participant__username', 'participant__email')
    list_filter = ('status', 'registered_at')
    autocomplete_fields = ['event', 'participant']
