"""
URL routing configuration for the Events module in EventGrid.
"""
from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    # Event Discovery & Overview
    path('', views.event_list_view, name='event_list'),
    path('create/', views.event_create_view, name='event_create'),
    path('my-events/', views.my_events_view, name='my_events'),
    path('managed/', views.my_events_view, name='managed_events'),

    # Registrations for Students & Admin/Managers
    path('my-registrations/', views.my_registrations_view, name='my_registrations'),
    path('my-history/', views.my_history_view, name='my_history'),
    path('all-registrations/', views.all_registrations_view, name='all_registrations'),

    # Announcements and Updates
    path('updates/', views.event_updates_list_view, name='event_updates_list'),
    path('updates/create/', views.event_update_create_view, name='announcement_create'),
    path('updates/<int:update_id>/edit/', views.event_update_edit_view, name='announcement_edit'),
    path('updates/<int:update_id>/delete/', views.event_update_delete_view, name='announcement_delete'),
    path('<int:pk>/updates/create/', views.event_update_create_view, name='event_update_create'),

    # Event Detail & Lifecycle
    path('<int:pk>/', views.event_detail_view, name='event_detail'),
    path('<int:pk>/edit/', views.event_edit_view, name='event_edit'),
    path('<int:pk>/publish/', views.event_publish_view, name='event_publish'),
    path('<int:pk>/cancel/', views.event_cancel_view, name='event_cancel'),
    path('<int:pk>/delete/', views.event_delete_view, name='event_delete'),

    # Event-Specific Registrations
    path('<int:pk>/register/', views.event_register_view, name='event_register'),
    path('<int:pk>/registrations/', views.event_registrations_list_view, name='event_registrations_list'),
]
