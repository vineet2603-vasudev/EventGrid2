"""
URL routing configuration for the Notification & Incident Management module in EventGrid.
"""
from django.urls import path
from . import views

app_name = 'notifications'

urlpatterns = [
    # In-App Notification Center
    path('notifications/', views.notification_list_view, name='notification_list'),
    path('notifications/<int:notification_id>/read/', views.mark_notification_read_view, name='mark_notification_read'),
    path('notifications/mark-all-read/', views.mark_all_notifications_read_view, name='mark_all_notifications_read'),

    # Incident Management
    path('incidents/', views.incident_list_view, name='incident_list'),
    path('incidents/create/<int:event_id>/', views.incident_create_view, name='incident_create'),
    path('incidents/<int:incident_id>/', views.incident_detail_view, name='incident_detail'),
    path('incidents/<int:incident_id>/assign/', views.incident_assign_view, name='incident_assign'),
    path('incidents/<int:incident_id>/acknowledge/', views.incident_acknowledge_view, name='incident_acknowledge'),
    path('incidents/<int:incident_id>/update-status/', views.incident_update_status_view, name='incident_update_status'),
    path('incidents/assignment/<int:assignment_id>/respond/', views.incident_respond_assignment_view, name='incident_respond_assignment'),

    # Manpower Requests
    path('manpower/', views.manpower_request_list_view, name='manpower_list'),
    path('manpower/create/<int:event_id>/', views.manpower_request_create_view, name='manpower_create'),
    path('manpower/<int:request_id>/', views.manpower_request_detail_view, name='manpower_detail'),
    path('manpower/<int:request_id>/respond/', views.manpower_respond_view, name='manpower_respond'),
    path('manpower/response/<int:response_id>/confirm/', views.manpower_confirm_response_view, name='manpower_confirm_response'),
    path('manpower/<int:request_id>/cancel/', views.manpower_cancel_view, name='manpower_cancel'),
]
