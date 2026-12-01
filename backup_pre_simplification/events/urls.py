"""
URL routing configuration for the Events module.
"""
from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    # Event Discovery & Overview
    path('', views.event_list_view, name='event_list'),
    path('create/', views.event_create_view, name='event_create'),
    path('my-registrations/', views.my_registrations_view, name='my_registrations'),
    path('managed/', views.managed_events_view, name='managed_events'),

    # Event Detail & Lifecycle
    path('<int:pk>/', views.event_detail_view, name='event_detail'),
    path('<int:pk>/edit/', views.event_edit_view, name='event_edit'),
    path('<int:pk>/publish/', views.event_publish_view, name='event_publish'),
    path('<int:pk>/cancel/', views.event_cancel_view, name='event_cancel'),
    path('<int:pk>/complete/', views.event_complete_view, name='event_complete'),

    # Participant Registration
    path('<int:pk>/register/', views.event_register_view, name='event_register'),
    path('<int:pk>/registrations/', views.event_registrations_list_view, name='event_registrations_list'),
    path('registrations/<int:reg_pk>/cancel/', views.registration_cancel_view, name='registration_cancel'),
]
