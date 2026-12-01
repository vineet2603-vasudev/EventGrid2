"""
Views for the Reports & Analytics Module in EventGrid.
Provides dashboards, filtered metrics views, CSV exports, printable reports,
and personal volunteer engagement summaries.
"""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect
from django.utils import timezone

from django.contrib.auth.models import User
from events.models import Event
from operations.models import Attendance
from organizations.models import Organization, Department, Club
from reports.scoping import (
    is_manager_or_admin,
    get_scoped_events,
)
from reports.services import (
    get_overview_metrics,
    get_event_reports,
    get_volunteer_reports,
    get_attendance_reports,
    get_team_task_reports,
    get_incident_reports,
    get_personal_volunteer_summary,
    export_events_csv,
    export_volunteers_csv,
    export_attendance_csv,
    export_teams_tasks_csv,
    export_incidents_csv,
    export_personal_summary_csv,
)


@login_required
def reports_dashboard_view(request):
    """
    Main executive reports dashboard. If the user is an ordinary volunteer with no
    managerial scopes, redirects seamlessly to their personal volunteer summary.
    """
    if not is_manager_or_admin(request.user):
        return redirect('reports:my_volunteer_summary')

    scoped_events = get_scoped_events(request.user)
    overview = get_overview_metrics(scoped_events)

    context = {
        'overview': overview,
        'scoped_events_count': scoped_events.count(),
        'is_superuser': request.user.is_superuser,
    }
    return render(request, 'reports/reports_dashboard.html', context)


@login_required
def event_reports_view(request):
    """
    Detailed event analytics view with search and multi-attribute filters.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view event reports.")

    scoped_events = get_scoped_events(request.user)
    event_data = get_event_reports(scoped_events, filters=request.GET)

    # Context filters
    categories = Event.CATEGORY_CHOICES
    statuses = Event.STATUS_CHOICES
    organizations = Organization.objects.filter(
        id__in=scoped_events.values_list('organization_id', flat=True).distinct()
    )
    departments = Department.objects.filter(
        id__in=scoped_events.values_list('department_id', flat=True).distinct()
    )
    clubs = Club.objects.filter(
        id__in=scoped_events.values_list('organizer_club_id', flat=True).distinct()
    )

    context = {
        'event_data': event_data,
        'scoped_events': scoped_events,
        'categories': categories,
        'statuses': statuses,
        'organizations': organizations,
        'departments': departments,
        'clubs': clubs,
        'filters': request.GET,
    }
    return render(request, 'reports/event_reports.html', context)


@login_required
def export_event_reports_csv_view(request):
    """
    CSV export for event analytics.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to export event reports.")

    scoped_events = get_scoped_events(request.user)
    return export_events_csv(scoped_events, filters=request.GET)


@login_required
def volunteer_reports_view(request):
    """
    Volunteer engagement reports: hours, applications, assignments, and tasks.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view volunteer reports.")

    scoped_events = get_scoped_events(request.user)
    search_query = request.GET.get('search', '')
    volunteers_data = get_volunteer_reports(scoped_events, search=search_query)

    context = {
        'volunteers_data': volunteers_data,
        'search': search_query,
    }
    return render(request, 'reports/volunteer_reports.html', context)


@login_required
def export_volunteer_reports_csv_view(request):
    """
    CSV export for volunteer engagement data.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to export volunteer reports.")

    scoped_events = get_scoped_events(request.user)
    return export_volunteers_csv(scoped_events, search=request.GET.get('search', ''))


@login_required
def attendance_reports_view(request):
    """
    Daily attendance records, punctuality rates, and duration hours.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view attendance reports.")

    scoped_events = get_scoped_events(request.user)
    att_data = get_attendance_reports(scoped_events, filters=request.GET)
    volunteers = User.objects.filter(
        id__in=Attendance.objects.filter(event__in=scoped_events).values_list('volunteer_id', flat=True).distinct()
    ).order_by('username')

    context = {
        'records': att_data['records'],
        'summary': att_data['summary'],
        'scoped_events': scoped_events,
        'volunteers': volunteers,
        'filters': request.GET,
    }
    return render(request, 'reports/attendance_reports.html', context)


@login_required
def export_attendance_reports_csv_view(request):
    """
    CSV export for attendance records.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to export attendance reports.")

    scoped_events = get_scoped_events(request.user)
    return export_attendance_csv(scoped_events, filters=request.GET)


@login_required
def team_task_reports_view(request):
    """
    Operational squad performance and task completion tracking.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view squad reports.")

    scoped_events = get_scoped_events(request.user)
    team_data = get_team_task_reports(scoped_events, filters=request.GET)

    context = {
        'team_reports': team_data['team_reports'],
        'task_summary': team_data['task_summary'],
        'scoped_events': scoped_events,
        'filters': request.GET,
    }
    return render(request, 'reports/team_task_reports.html', context)


@login_required
def export_team_task_reports_csv_view(request):
    """
    CSV export for team and task metrics.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to export squad reports.")

    scoped_events = get_scoped_events(request.user)
    return export_teams_tasks_csv(scoped_events, filters=request.GET)


@login_required
def incident_reports_view(request):
    """
    Incident management overview, category breakdown, and average resolution time.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view incident reports.")

    scoped_events = get_scoped_events(request.user)
    incident_data = get_incident_reports(scoped_events, filters=request.GET)

    context = {
        'incident_items': incident_data['incident_items'],
        'summary': incident_data['summary'],
        'scoped_events': scoped_events,
        'filters': request.GET,
    }
    return render(request, 'reports/incident_reports.html', context)


@login_required
def export_incident_reports_csv_view(request):
    """
    CSV export for contingency incidents and resolution metrics.
    """
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to export incident reports.")

    scoped_events = get_scoped_events(request.user)
    return export_incidents_csv(scoped_events, filters=request.GET)


@login_required
def my_volunteer_summary_view(request):
    """
    Self-service personal volunteer report for any authenticated user.
    """
    summary = get_personal_volunteer_summary(request.user)
    context = {
        'summary': summary,
    }
    return render(request, 'reports/my_volunteer_summary.html', context)


@login_required
def export_my_summary_csv_view(request):
    """
    CSV export for personal volunteer summary.
    """
    return export_personal_summary_csv(request.user)


@login_required
def printable_report_view(request, report_type):
    """
    Standalone printable layout styled for printer and PDF export via @media print.
    """
    if report_type == 'my-summary':
        summary = get_personal_volunteer_summary(request.user)
        context = {
            'report_type': 'my-summary',
            'report_title': f"Personal Volunteer Summary - {request.user.get_full_name() or request.user.username}",
            'summary': summary,
            'generated_at': timezone.now(),
        }
        return render(request, 'reports/printable_report.html', context)

    # Managerial printable reports
    if not is_manager_or_admin(request.user):
        raise PermissionDenied("You do not have administrative permissions to view this printable report.")

    scoped_events = get_scoped_events(request.user)
    context = {
        'report_type': report_type,
        'generated_at': timezone.now(),
        'scoped_events_count': scoped_events.count(),
    }

    if report_type == 'overview':
        context['report_title'] = "Executive Platform Overview Report"
        context['overview'] = get_overview_metrics(scoped_events)
    elif report_type == 'events':
        context['report_title'] = "Comprehensive Events Analytics Report"
        context['event_data'] = get_event_reports(scoped_events, filters=request.GET)
    elif report_type == 'volunteers':
        context['report_title'] = "Volunteer Engagement & Hours Report"
        context['volunteers_data'] = get_volunteer_reports(scoped_events, search=request.GET.get('search', ''))
    elif report_type == 'attendance':
        context['report_title'] = "Volunteer Attendance & Punctuality Report"
        context['att_data'] = get_attendance_reports(scoped_events, filters=request.GET)
    elif report_type == 'teams-tasks':
        context['report_title'] = "Squad Performance & Task Completion Report"
        context['team_data'] = get_team_task_reports(scoped_events, filters=request.GET)
    elif report_type == 'incidents':
        context['report_title'] = "Incidents & Resolution Analytics Report"
        context['incident_data'] = get_incident_reports(scoped_events, filters=request.GET)
    else:
        raise PermissionDenied("Invalid report type specified.")

    return render(request, 'reports/printable_report.html', context)
