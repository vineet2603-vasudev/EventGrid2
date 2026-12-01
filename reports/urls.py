"""
URL configuration for the Reports & Analytics Module in EventGrid.
Provides paths for executive dashboards, individual report categories,
CSV export handlers, printable views, and personal volunteer summaries.
"""
from django.urls import path
from reports import views

app_name = 'reports'

urlpatterns = [
    # Main Executive Dashboard
    path('', views.reports_dashboard_view, name='reports_dashboard'),

    # Event Reports & Export
    path('events/', views.event_reports_view, name='event_reports'),
    path('events/export/', views.export_event_reports_csv_view, name='export_event_reports_csv'),

    # Volunteer Engagement Reports & Export
    path('volunteers/', views.volunteer_reports_view, name='volunteer_reports'),
    path('volunteers/export/', views.export_volunteer_reports_csv_view, name='export_volunteer_reports_csv'),

    # Attendance & Punctuality Reports & Export
    path('attendance/', views.attendance_reports_view, name='attendance_reports'),
    path('attendance/export/', views.export_attendance_reports_csv_view, name='export_attendance_reports_csv'),

    # Operational Squads & Tasks Reports & Export
    path('teams-tasks/', views.team_task_reports_view, name='team_task_reports'),
    path('teams-tasks/export/', views.export_team_task_reports_csv_view, name='export_team_task_reports_csv'),

    # Contingency & Incident Reports & Export
    path('incidents/', views.incident_reports_view, name='incident_reports'),
    path('incidents/export/', views.export_incident_reports_csv_view, name='export_incident_reports_csv'),

    # Personal Volunteer Summary (Self-service)
    path('my-summary/', views.my_volunteer_summary_view, name='my_volunteer_summary'),
    path('my-summary/export/', views.export_my_summary_csv_view, name='export_my_summary_csv'),

    # Standalone Printable View (PDF/Print friendly)
    path('print/<str:report_type>/', views.printable_report_view, name='printable_report'),
]
