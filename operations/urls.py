"""
URL routing configuration for the Operations & Volunteer Management Module in EventGrid.
"""
from django.urls import path
from . import views

app_name = 'operations'

urlpatterns = [
    # ML Volunteer Recommender & Dataset Sync (Managers & Admins)
    path('ml-recommendations/', views.ml_volunteer_recommend_view, name='ml_recommend'),
    path('ml-recommendations/retrain/', views.ml_model_retrain_view, name='ml_retrain'),
    path('volunteers/import-dataset/', views.import_volunteer_dataset_view, name='import_dataset'),

    # Volunteer Directory & Assignment (Managers & Admins)
    path('volunteers/', views.volunteer_list_view, name='volunteer_list'),
    path('volunteers/<int:user_id>/', views.volunteer_detail_view, name='volunteer_detail'),
    path('event/<int:event_id>/assign/', views.event_assign_volunteer_view, name='event_assign_volunteer'),
    path('assignments/', views.assignment_list_view, name='assignment_list'),
    path('assignments/<int:assignment_id>/edit/', views.assignment_edit_view, name='assignment_edit'),
    path('assignments/<int:assignment_id>/delete/', views.assignment_delete_view, name='assignment_delete'),

    # Attendance Monitoring & Correction (Managers & Admins)
    path('attendance/', views.all_attendance_list_view, name='attendance_list'),
    path('attendance/all/', views.all_attendance_list_view, name='all_attendance_list'),
    path('event/<int:event_id>/attendance/', views.event_attendance_list_view, name='event_attendance_list'),
    path('attendance/<int:attendance_id>/correct/', views.attendance_correct_view, name='attendance_correct'),

    # Volunteer Self-Service: Assignments & Punch In / Out
    path('my-assignments/', views.my_assignments_view, name='my_assignments'),
    path('assignments/<int:assignment_id>/', views.assignment_detail_view, name='assignment_detail'),
    path('assignments/<int:assignment_id>/punch-in/', views.punch_in_view, name='punch_in'),
    path('assignments/<int:assignment_id>/punch-out/', views.punch_out_view, name='punch_out'),
    path('my-attendance/', views.my_attendance_view, name='my_attendance'),

    # Volunteer Self-Service: Availability Management
    path('availability/', views.my_availability_view, name='my_availability'),
    path('availability/list/', views.my_availability_view, name='availability_list'),
    path('availability/add/', views.availability_add_view, name='availability_add'),
    path('availability/<int:avail_id>/edit/', views.availability_edit_view, name='availability_edit'),
    path('availability/<int:avail_id>/delete/', views.availability_delete_view, name='availability_delete'),
]
