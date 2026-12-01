"""
URL routing configuration for the Operations (Volunteer Management) module.
"""
from django.urls import path
from . import views

app_name = 'operations'

urlpatterns = [
    # Volunteer Dashboard & History
    path('volunteer/', views.volunteer_dashboard_view, name='volunteer_dashboard'),
    path('volunteer/history/', views.volunteer_history_view, name='volunteer_history'),

    # Volunteer Applications
    path('apply/<int:event_id>/', views.apply_volunteer_view, name='apply_volunteer'),
    path('my-applications/', views.my_applications_view, name='my_applications'),
    path('my-applications/<int:app_id>/withdraw/', views.withdraw_application_view, name='withdraw_application'),
    path('event/<int:event_id>/applications/', views.event_applications_list_view, name='event_applications_list'),
    path('event/<int:event_id>/applications/<int:app_id>/', views.application_detail_view, name='application_detail'),
    path('event/<int:event_id>/applications/<int:app_id>/review/', views.review_application_view, name='review_application'),

    # Availability Management
    path('availability/', views.availability_list_view, name='availability_list'),
    path('availability/add/', views.availability_add_view, name='availability_add'),
    path('availability/<int:avail_id>/edit/', views.availability_edit_view, name='availability_edit'),
    path('availability/<int:avail_id>/delete/', views.availability_delete_view, name='availability_delete'),

    # Assignments & Operations
    path('assignments/', views.my_assignments_view, name='my_assignments'),
    path('assignments/<int:assignment_id>/', views.assignment_detail_view, name='assignment_detail'),
    path('assignments/<int:assignment_id>/respond/', views.respond_assignment_view, name='respond_assignment'),
    path('assignments/<int:assignment_id>/cancel/', views.cancel_assignment_view, name='cancel_assignment'),
    path('event/<int:event_id>/assign-volunteer/', views.assign_volunteer_view, name='assign_volunteer'),
    path('event/<int:event_id>/backup-volunteers/', views.backup_volunteers_view, name='backup_volunteers'),

    # Team Management
    path('event/<int:event_id>/teams/', views.team_list_view, name='team_list'),
    path('event/<int:event_id>/teams/create/', views.team_create_view, name='team_create'),
    path('teams/<int:team_id>/', views.team_detail_view, name='team_detail'),
    path('teams/<int:team_id>/edit/', views.team_edit_view, name='team_edit'),
    path('teams/<int:team_id>/toggle-status/', views.team_toggle_status_view, name='team_toggle_status'),
    path('teams/<int:team_id>/members/', views.team_members_view, name='team_members'),
    path('teams/<int:team_id>/members/add/', views.team_add_member_view, name='team_add_member'),
    path('teams/<int:team_id>/members/<int:membership_id>/remove/', views.team_remove_member_view, name='team_remove_member'),

    # Task Management
    path('teams/<int:team_id>/tasks/', views.task_list_view, name='task_list'),
    path('teams/<int:team_id>/tasks/create/', views.task_create_view, name='task_create'),
    path('tasks/<int:task_id>/', views.task_detail_view, name='task_detail'),
    path('tasks/<int:task_id>/edit/', views.task_edit_view, name='task_edit'),
    path('tasks/<int:task_id>/update-status/', views.task_update_status_view, name='task_update_status'),
    path('my-tasks/', views.my_tasks_view, name='my_tasks'),

    # Event Team & Operations Dashboard
    path('event/<int:event_id>/team-dashboard/', views.event_team_dashboard_view, name='event_team_dashboard'),

    # Attendance Management
    path('attendance/', views.attendance_dashboard_view, name='attendance_dashboard'),
    path('attendance/event/<int:event_id>/', views.event_attendance_view, name='event_attendance'),
    path('attendance/event/<int:event_id>/generate-absent/', views.generate_absent_records_view, name='generate_absent_records'),
    path('attendance/<int:attendance_id>/', views.attendance_detail_view, name='attendance_detail'),
    path('attendance/<int:attendance_id>/correct/', views.attendance_correction_view, name='attendance_correction'),
    path('attendance/check-in/<int:assignment_id>/', views.volunteer_checkin_view, name='volunteer_checkin'),
    path('attendance/check-out/<int:assignment_id>/', views.volunteer_checkout_view, name='volunteer_checkout'),
    path('my-attendance/', views.my_attendance_history_view, name='my_attendance'),
]
