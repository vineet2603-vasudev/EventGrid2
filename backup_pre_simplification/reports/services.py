"""
Analytics, aggregation, and export services for the Reports & Analytics Module in EventGrid.
Implements data calculations, hour tracking, punctuality ratios, resolution metrics,
and standard CSV file stream generators.
"""
import csv
import datetime
from django.contrib.auth.models import User
from django.db.models import Count, Q, Avg, Sum
from django.http import HttpResponse
from django.utils import timezone

from events.models import Event, EventRegistration
from operations.models import (
    VolunteerApplication,
    VolunteerAssignment,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from notifications.models import (
    Incident,
    IncidentAssignment,
    ManpowerRequest,
    ManpowerResponse,
)


# ==============================================================================
# Helper Utilities
# ==============================================================================

def calculate_hours_between(start_dt, end_dt):
    """
    Calculate hours elapsed between two datetimes as a float rounded to 2 decimal places.
    """
    if not start_dt or not end_dt or end_dt <= start_dt:
        return 0.0
    seconds = (end_dt - start_dt).total_seconds()
    return round(seconds / 3600.0, 2)


# ==============================================================================
# 1. Executive / General Dashboard Overview Metrics
# ==============================================================================

def get_overview_metrics(scoped_events):
    """
    Computes high-level platform/organization metrics scoped to the authorized events.
    """
    today = timezone.now().date()
    total_events = scoped_events.count()
    published_events = scoped_events.filter(status='PUBLISHED').count()
    completed_events = scoped_events.filter(status='COMPLETED').count()
    cancelled_events = scoped_events.filter(status='CANCELLED').count()
    upcoming_events = scoped_events.filter(start_date__gte=today).exclude(status='CANCELLED').count()
    draft_events = scoped_events.filter(status='DRAFT').count()

    total_registrations = EventRegistration.objects.filter(
        event__in=scoped_events
    ).count()

    total_applications = VolunteerApplication.objects.filter(
        event__in=scoped_events
    ).count()
    approved_applications = VolunteerApplication.objects.filter(
        event__in=scoped_events,
        status='APPROVED'
    ).count()

    active_assignments = VolunteerAssignment.objects.filter(
        event__in=scoped_events,
        status__in=['ASSIGNED', 'CONFIRMED']
    ).count()

    total_teams = Team.objects.filter(event__in=scoped_events).count()

    tasks_qs = Task.objects.filter(event__in=scoped_events)
    total_tasks = tasks_qs.count()
    completed_tasks = tasks_qs.filter(status='COMPLETED').count()
    in_progress_tasks = tasks_qs.filter(status='IN_PROGRESS').count()
    task_completion_rate = (
        round((completed_tasks / total_tasks) * 100, 1) if total_tasks > 0 else 0.0
    )

    attendance_qs = Attendance.objects.filter(event__in=scoped_events)
    total_attendance = attendance_qs.count()
    present_attendance = attendance_qs.filter(status__in=['PRESENT', 'LATE']).count()
    attendance_rate = (
        round((present_attendance / total_attendance) * 100, 1)
        if total_attendance > 0
        else 0.0
    )

    incidents_qs = Incident.objects.filter(event__in=scoped_events)
    total_incidents = incidents_qs.count()
    open_incidents = incidents_qs.exclude(status__in=['RESOLVED', 'CLOSED']).count()
    resolved_incidents = incidents_qs.filter(status__in=['RESOLVED', 'CLOSED']).count()

    manpower_qs = ManpowerRequest.objects.filter(event__in=scoped_events)
    total_manpower_requests = manpower_qs.count()
    open_manpower_requests = manpower_qs.filter(status='OPEN').count()

    return {
        'total_events': total_events,
        'published_events': published_events,
        'completed_events': completed_events,
        'cancelled_events': cancelled_events,
        'upcoming_events': upcoming_events,
        'draft_events': draft_events,
        'total_registrations': total_registrations,
        'total_applications': total_applications,
        'approved_applications': approved_applications,
        'active_assignments': active_assignments,
        'total_teams': total_teams,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'task_completion_rate': task_completion_rate,
        'total_attendance': total_attendance,
        'present_attendance': present_attendance,
        'attendance_rate': attendance_rate,
        'total_incidents': total_incidents,
        'open_incidents': open_incidents,
        'resolved_incidents': resolved_incidents,
        'total_manpower_requests': total_manpower_requests,
        'open_manpower_requests': open_manpower_requests,
    }


# ==============================================================================
# 2. Event Reports & Filtering
# ==============================================================================

def get_event_reports(scoped_events, filters=None):
    """
    Returns filtered event records with aggregated counts for registrations,
    applications, assignments, teams, tasks, and incidents.
    """
    events_qs = scoped_events.select_related('organization', 'department', 'organizer_club')

    if filters:
        if filters.get('search'):
            search = filters['search'].strip()
            events_qs = events_qs.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search) |
                Q(organization__name__icontains=search)
            )
        if filters.get('event_id'):
            events_qs = events_qs.filter(id=filters['event_id'])
        if filters.get('department_id'):
            events_qs = events_qs.filter(department_id=filters['department_id'])
        if filters.get('club_id'):
            events_qs = events_qs.filter(organizer_club_id=filters['club_id'])
        if filters.get('category'):
            events_qs = events_qs.filter(category=filters['category'])
        if filters.get('status'):
            events_qs = events_qs.filter(status=filters['status'])
        if filters.get('date_from'):
            events_qs = events_qs.filter(start_date__gte=filters['date_from'])
        if filters.get('date_to'):
            events_qs = events_qs.filter(start_date__lte=filters['date_to'])
        if filters.get('organization_id'):
            events_qs = events_qs.filter(organization_id=filters['organization_id'])

    report_list = []
    for ev in events_qs:
        reg_count = ev.registrations.count()
        app_count = ev.volunteer_applications.count()
        assign_count = ev.volunteer_assignments.filter(status__in=['ASSIGNED', 'CONFIRMED', 'COMPLETED']).count()
        teams_count = ev.teams.count()
        tasks = ev.tasks.all()
        tasks_total = tasks.count()
        tasks_completed = tasks.filter(status='COMPLETED').count()
        task_rate = round((tasks_completed / tasks_total * 100), 1) if tasks_total > 0 else 0.0
        incidents_total = ev.incidents.count()
        incidents_open = ev.incidents.exclude(status__in=['RESOLVED', 'CLOSED']).count()
        sub_events_count = ev.sub_events.count()

        report_list.append({
            'event': ev,
            'registrations_count': reg_count,
            'applications_count': app_count,
            'assignments_count': assign_count,
            'teams_count': teams_count,
            'tasks_total': tasks_total,
            'tasks_completed': tasks_completed,
            'task_rate': task_rate,
            'incidents_total': incidents_total,
            'incidents_open': incidents_open,
            'sub_events_count': sub_events_count,
        })

    return report_list


# ==============================================================================
# 3. Volunteer Reports
# ==============================================================================

def get_volunteer_reports(scoped_events, search=None):
    """
    Computes individual volunteer performance metrics for volunteers active
    within the scoped events.
    """
    # Find all users who either applied or were assigned to any scoped event
    volunteer_ids = set()
    app_volunteer_ids = VolunteerApplication.objects.filter(
        event__in=scoped_events
    ).values_list('volunteer_id', flat=True)
    volunteer_ids.update(app_volunteer_ids)

    assign_volunteer_ids = VolunteerAssignment.objects.filter(
        event__in=scoped_events
    ).values_list('volunteer_id', flat=True)
    volunteer_ids.update(assign_volunteer_ids)

    users_qs = User.objects.filter(id__in=volunteer_ids).select_related('profile')

    if search:
        search = search.strip()
        users_qs = users_qs.filter(
            Q(username__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search)
        )

    volunteers_data = []
    for u in users_qs:
        apps = VolunteerApplication.objects.filter(volunteer=u, event__in=scoped_events)
        total_apps = apps.count()
        approved_apps = apps.filter(status='APPROVED').count()
        rejected_apps = apps.filter(status='REJECTED').count()

        assignments = VolunteerAssignment.objects.filter(volunteer=u, event__in=scoped_events).select_related('event')
        active_assignments = assignments.filter(status__in=['ASSIGNED', 'CONFIRMED']).count()
        completed_assignments = assignments.filter(status='COMPLETED').count()
        assigned_events_list = [a.event.title for a in assignments]
        assigned_event_titles = ", ".join(list(dict.fromkeys(assigned_events_list))) or "None"

        attendances = Attendance.objects.filter(volunteer=u, event__in=scoped_events)
        total_attendance = attendances.count()
        present_count = attendances.filter(status='PRESENT').count()
        late_count = attendances.filter(status='LATE').count()
        absent_count = attendances.filter(status='ABSENT').count()

        # Compute total volunteer hours from attendance check-in/out
        total_hours = 0.0
        for att in attendances:
            if att.check_in_time and att.check_out_time:
                total_hours += calculate_hours_between(att.check_in_time, att.check_out_time)

        completed_tasks = Task.objects.filter(
            assigned_to=u,
            event__in=scoped_events,
            status='COMPLETED'
        ).count()

        profile = getattr(u, 'profile', None)
        skills = profile.skills if profile and hasattr(profile, 'skills') else ''

        volunteers_data.append({
            'user': u,
            'skills': skills,
            'total_applications': total_apps,
            'approved_applications': approved_apps,
            'rejected_applications': rejected_apps,
            'active_assignments': active_assignments,
            'completed_assignments': completed_assignments,
            'assigned_event_titles': assigned_event_titles,
            'total_attendance': total_attendance,
            'present_count': present_count,
            'late_count': late_count,
            'absent_count': absent_count,
            'total_hours': round(total_hours, 2),
            'completed_tasks': completed_tasks,
        })

    # Sort volunteers by hours logged descending, then completed tasks
    volunteers_data.sort(key=lambda x: (x['total_hours'], x['completed_tasks']), reverse=True)
    return volunteers_data


# ==============================================================================
# 4. Attendance Reports
# ==============================================================================

def get_attendance_reports(scoped_events, filters=None):
    """
    Returns attendance records and punctuality summaries for scoped events.
    """
    att_qs = Attendance.objects.filter(
        event__in=scoped_events
    ).select_related('event', 'volunteer', 'volunteer_assignment', 'marked_by')

    if filters:
        if filters.get('event_id'):
            att_qs = att_qs.filter(event_id=filters['event_id'])
        if filters.get('volunteer_id'):
            att_qs = att_qs.filter(volunteer_id=filters['volunteer_id'])
        if filters.get('status'):
            att_qs = att_qs.filter(status=filters['status'])
        if filters.get('date_from'):
            att_qs = att_qs.filter(attendance_date__gte=filters['date_from'])
        if filters.get('date_to'):
            att_qs = att_qs.filter(attendance_date__lte=filters['date_to'])
        if filters.get('search'):
            search = filters['search'].strip()
            att_qs = att_qs.filter(
                Q(volunteer__username__icontains=search) |
                Q(volunteer__first_name__icontains=search) |
                Q(volunteer__last_name__icontains=search) |
                Q(event__title__icontains=search)
            )

    records = []
    total_hours_sum = 0.0

    for att in att_qs:
        duration = 0.0
        if att.check_in_time and att.check_out_time:
            duration = calculate_hours_between(att.check_in_time, att.check_out_time)
            total_hours_sum += duration

        records.append({
            'attendance': att,
            'duration_hours': duration,
        })

    total_count = att_qs.count()
    present_count = att_qs.filter(status='PRESENT').count()
    late_count = att_qs.filter(status='LATE').count()
    absent_count = att_qs.filter(status='ABSENT').count()
    not_marked_count = att_qs.filter(status='NOT_MARKED').count()

    present_pct = round((present_count / total_count * 100), 1) if total_count > 0 else 0.0
    late_pct = round((late_count / total_count * 100), 1) if total_count > 0 else 0.0
    absent_pct = round((absent_count / total_count * 100), 1) if total_count > 0 else 0.0
    not_marked_pct = round((not_marked_count / total_count * 100), 1) if total_count > 0 else 0.0

    total_assigned_volunteers = VolunteerAssignment.objects.filter(
        event__in=scoped_events,
        status__in=['ASSIGNED', 'CONFIRMED']
    )
    if filters and filters.get('event_id'):
        total_assigned_volunteers = total_assigned_volunteers.filter(event_id=filters['event_id'])
    total_assigned_count = total_assigned_volunteers.values('volunteer_id').distinct().count()

    summary = {
        'total_count': total_count,
        'total_assigned_volunteers': total_assigned_count,
        'present_count': present_count,
        'present_pct': present_pct,
        'late_count': late_count,
        'late_pct': late_pct,
        'absent_count': absent_count,
        'absent_pct': absent_pct,
        'not_marked_count': not_marked_count,
        'not_marked_pct': not_marked_pct,
        'total_hours_sum': round(total_hours_sum, 2),
    }

    return {
        'records': records,
        'summary': summary,
    }


# ==============================================================================
# 5. Team & Task Reports
# ==============================================================================

def get_team_task_reports(scoped_events, filters=None):
    """
    Computes squad progress, task completion rates, and status breakdowns.
    """
    teams_qs = Team.objects.filter(
        event__in=scoped_events
    ).select_related('event', 'event__organization')

    if filters:
        if filters.get('event_id'):
            teams_qs = teams_qs.filter(event_id=filters['event_id'])
        if filters.get('search'):
            search = filters['search'].strip()
            teams_qs = teams_qs.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search) |
                Q(event__title__icontains=search)
            )

    team_reports = []
    for team in teams_qs:
        leads = TeamMembership.objects.filter(
            team=team,
            role='TEAM_LEAD',
            is_active=True
        ).select_related('volunteer')
        lead_names = ", ".join([l.volunteer.get_full_name() or l.volunteer.username for l in leads]) or "None"

        member_count = TeamMembership.objects.filter(team=team, is_active=True).count()

        tasks = team.tasks.all()
        total_tasks = tasks.count()
        completed = tasks.filter(status='COMPLETED').count()
        in_progress = tasks.filter(status='IN_PROGRESS').count()
        pending = tasks.filter(status='PENDING').count()
        blocked = tasks.filter(status='BLOCKED').count()

        completion_rate = round((completed / total_tasks * 100), 1) if total_tasks > 0 else 0.0

        team_reports.append({
            'team': team,
            'lead_names': lead_names,
            'member_count': member_count,
            'total_tasks': total_tasks,
            'completed_tasks': completed,
            'in_progress_tasks': in_progress,
            'pending_tasks': pending,
            'blocked_tasks': blocked,
            'completion_rate': completion_rate,
        })

    # Global task summary for scoped events
    all_tasks = Task.objects.filter(event__in=scoped_events)
    if filters and filters.get('event_id'):
        all_tasks = all_tasks.filter(event_id=filters['event_id'])

    total_tasks_global = all_tasks.count()
    completed_global = all_tasks.filter(status='COMPLETED').count()
    in_progress_global = all_tasks.filter(status='IN_PROGRESS').count()
    pending_global = all_tasks.filter(status='PENDING').count()
    blocked_global = all_tasks.filter(status='BLOCKED').count()
    completion_rate_global = (
        round((completed_global / total_tasks_global * 100), 1)
        if total_tasks_global > 0
        else 0.0
    )

    priority_breakdown = {
        'urgent': all_tasks.filter(priority='URGENT').count(),
        'high': all_tasks.filter(priority='HIGH').count(),
        'medium': all_tasks.filter(priority='MEDIUM').count(),
        'low': all_tasks.filter(priority='LOW').count(),
    }

    total_assigned_members = TeamMembership.objects.filter(
        team__in=teams_qs,
        is_active=True
    ).values('volunteer_id').distinct().count()

    return {
        'team_reports': team_reports,
        'task_summary': {
            'total_teams': teams_qs.count(),
            'total_assigned_members': total_assigned_members,
            'total': total_tasks_global,
            'completed': completed_global,
            'in_progress': in_progress_global,
            'pending': pending_global,
            'blocked': blocked_global,
            'completion_rate': completion_rate_global,
            'priority': priority_breakdown,
        }
    }


# ==============================================================================
# 6. Incident & Contingency Reports
# ==============================================================================

def get_incident_reports(scoped_events, filters=None):
    """
    Computes incident metrics, priority/category breakdowns, average resolution times,
    and manpower request fulfillments.
    """
    incidents_qs = Incident.objects.filter(
        event__in=scoped_events
    ).select_related('event', 'reported_by', 'assigned_team', 'assigned_to')

    if filters:
        if filters.get('event_id'):
            incidents_qs = incidents_qs.filter(event_id=filters['event_id'])
        if filters.get('category'):
            incidents_qs = incidents_qs.filter(category=filters['category'])
        if filters.get('priority'):
            incidents_qs = incidents_qs.filter(priority=filters['priority'])
        if filters.get('status'):
            incidents_qs = incidents_qs.filter(status=filters['status'])
        if filters.get('search'):
            search = filters['search'].strip()
            incidents_qs = incidents_qs.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search) |
                Q(location_zone__icontains=search) |
                Q(event__title__icontains=search)
            )

    total_incidents = incidents_qs.count()
    open_incidents = incidents_qs.exclude(status__in=['RESOLVED', 'CLOSED']).count()
    resolved_incidents = incidents_qs.filter(status__in=['RESOLVED', 'CLOSED']).count()

    # Resolution time calculation
    resolution_times = []
    incident_items = []

    for inc in incidents_qs:
        res_time_hours = None
        if inc.resolved_at and inc.created_at and inc.resolved_at >= inc.created_at:
            res_time_hours = round(
                (inc.resolved_at - inc.created_at).total_seconds() / 3600.0, 2
            )
            resolution_times.append(res_time_hours)

        incident_items.append({
            'incident': inc,
            'resolution_time_hours': res_time_hours,
        })

    avg_resolution_time = (
        round(sum(resolution_times) / len(resolution_times), 2)
        if resolution_times
        else 0.0
    )

    # Breakdown by category
    categories = [
        'TECHNICAL', 'ELECTRICAL', 'INTERNET', 'EQUIPMENT',
        'LOGISTICS', 'SECURITY', 'MEDICAL', 'OTHER'
    ]
    category_counts = {
        cat: incidents_qs.filter(category=cat).count() for cat in categories
    }

    # Breakdown by priority
    priorities = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    priority_counts = {
        p: incidents_qs.filter(priority=p).count() for p in priorities
    }

    # Breakdown by status
    statuses = ['REPORTED', 'ACKNOWLEDGED', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED']
    status_counts = {
        s: incidents_qs.filter(status=s).count() for s in statuses
    }

    # Manpower Requests Summary
    manpower_qs = ManpowerRequest.objects.filter(event__in=scoped_events)
    if filters and filters.get('event_id'):
        manpower_qs = manpower_qs.filter(event_id=filters['event_id'])

    total_manpower = manpower_qs.count()
    open_manpower = manpower_qs.filter(status='OPEN').count()
    filled_manpower = manpower_qs.filter(status__in=['FILLED', 'CLOSED']).count()
    partially_filled_manpower = manpower_qs.filter(status='PARTIALLY_FILLED').count()
    total_requested_volunteers = manpower_qs.aggregate(sum_qty=Sum('quantity'))['sum_qty'] or 0

    return {
        'incident_items': incident_items,
        'summary': {
            'total': total_incidents,
            'open': open_incidents,
            'resolved': resolved_incidents,
            'avg_resolution_time_hours': avg_resolution_time,
            'by_category': category_counts,
            'by_priority': priority_counts,
            'by_status': status_counts,
            'manpower': {
                'total_requests': total_manpower,
                'open_requests': open_manpower,
                'filled_requests': filled_manpower,
                'partially_filled_requests': partially_filled_manpower,
                'total_requested_volunteers': total_requested_volunteers,
            }
        }
    }


# ==============================================================================
# 7. Personal Volunteer Summary (Self-service for ordinary users)
# ==============================================================================

def get_personal_volunteer_summary(user):
    """
    Computes self-service reporting metrics for an individual volunteer:
    applications, assignments, attendance logs, hours volunteered, and tasks.
    """
    apps = VolunteerApplication.objects.filter(volunteer=user).select_related('event')
    total_applications = apps.count()
    approved_applications = apps.filter(status='APPROVED').count()
    pending_applications = apps.filter(status='PENDING').count()
    rejected_applications = apps.filter(status='REJECTED').count()

    assignments = VolunteerAssignment.objects.filter(volunteer=user).select_related('event')
    total_assignments = assignments.count()
    active_assignments = assignments.filter(status__in=['ASSIGNED', 'CONFIRMED']).count()
    completed_assignments = assignments.filter(status='COMPLETED').count()

    attendances = Attendance.objects.filter(volunteer=user).select_related('event')
    total_attendance = attendances.count()
    present_count = attendances.filter(status='PRESENT').count()
    late_count = attendances.filter(status='LATE').count()
    absent_count = attendances.filter(status='ABSENT').count()

    total_hours = 0.0
    attendance_records = []
    for att in attendances:
        duration = 0.0
        if att.check_in_time and att.check_out_time:
            duration = calculate_hours_between(att.check_in_time, att.check_out_time)
            total_hours += duration
        attendance_records.append({
            'attendance': att,
            'duration_hours': duration,
        })

    tasks = Task.objects.filter(assigned_to=user).select_related('event', 'team')
    total_tasks = tasks.count()
    completed_tasks = tasks.filter(status='COMPLETED').count()
    in_progress_tasks = tasks.filter(status='IN_PROGRESS').count()
    pending_tasks = tasks.filter(status='PENDING').count()
    task_completion_rate = (
        round((completed_tasks / total_tasks * 100), 1) if total_tasks > 0 else 0.0
    )

    team_memberships = TeamMembership.objects.filter(
        volunteer=user,
        is_active=True
    ).select_related('team', 'team__event')

    return {
        'total_applications': total_applications,
        'approved_applications': approved_applications,
        'pending_applications': pending_applications,
        'rejected_applications': rejected_applications,
        'total_assignments': total_assignments,
        'active_assignments': active_assignments,
        'completed_assignments': completed_assignments,
        'total_attendance': total_attendance,
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'total_hours': round(total_hours, 2),
        'attendance_records': attendance_records,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'pending_tasks': pending_tasks,
        'task_completion_rate': task_completion_rate,
        'team_memberships': team_memberships,
        'assignments': assignments,
    }


# ==============================================================================
# 8. CSV Export Generators
# ==============================================================================

def export_events_csv(scoped_events, filters=None):
    """
    Streams CSV containing comprehensive event metrics.
    """
    event_data = get_event_reports(scoped_events, filters)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="event_reports.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Event ID',
        'Title',
        'Organization',
        'Category',
        'Status',
        'Start Date',
        'End Date',
        'Registrations',
        'Volunteer Applications',
        'Assigned Volunteers',
        'Teams Count',
        'Total Tasks',
        'Completed Tasks',
        'Task Completion Rate (%)',
        'Total Incidents',
        'Open Incidents',
    ])

    for item in event_data:
        ev = item['event']
        writer.writerow([
            ev.id,
            ev.title,
            ev.organization.name if ev.organization else '',
            ev.get_category_display() if hasattr(ev, 'get_category_display') else ev.category,
            ev.get_status_display() if hasattr(ev, 'get_status_display') else ev.status,
            ev.start_date.isoformat() if ev.start_date else '',
            ev.end_date.isoformat() if ev.end_date else '',
            item['registrations_count'],
            item['applications_count'],
            item['assignments_count'],
            item['teams_count'],
            item['tasks_total'],
            item['tasks_completed'],
            f"{item['task_rate']}%",
            item['incidents_total'],
            item['incidents_open'],
        ])

    return response


def export_volunteers_csv(scoped_events, search=None):
    """
    Streams CSV containing volunteer engagement and performance data.
    """
    volunteers_data = get_volunteer_reports(scoped_events, search)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="volunteer_reports.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Volunteer ID',
        'Username',
        'Full Name',
        'Email',
        'Skills',
        'Total Applications',
        'Approved Applications',
        'Rejected Applications',
        'Active Assignments',
        'Completed Assignments',
        'Assigned Events',
        'Total Attendance Days',
        'Present Count',
        'Late Count',
        'Absent Count',
        'Total Hours Volunteered',
        'Completed Tasks',
    ])

    for item in volunteers_data:
        u = item['user']
        full_name = u.get_full_name() or u.username
        writer.writerow([
            u.id,
            u.username,
            full_name,
            u.email,
            item['skills'],
            item['total_applications'],
            item['approved_applications'],
            item['rejected_applications'],
            item['active_assignments'],
            item['completed_assignments'],
            item['assigned_event_titles'],
            item['total_attendance'],
            item['present_count'],
            item['late_count'],
            item['absent_count'],
            item['total_hours'],
            item['completed_tasks'],
        ])

    return response


def export_attendance_csv(scoped_events, filters=None):
    """
    Streams CSV containing raw and calculated attendance records.
    """
    data = get_attendance_reports(scoped_events, filters)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="attendance_reports.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Record ID',
        'Event Title',
        'Volunteer Username',
        'Volunteer Name',
        'Date',
        'Check-In Time',
        'Check-Out Time',
        'Duration (Hours)',
        'Status',
        'Marked/Corrected By',
        'Correction Reason',
    ])

    for item in data['records']:
        att = item['attendance']
        check_in_str = att.check_in_time.strftime('%Y-%m-%d %H:%M:%S') if att.check_in_time else ''
        check_out_str = att.check_out_time.strftime('%Y-%m-%d %H:%M:%S') if att.check_out_time else ''
        marked_by_str = att.marked_by.username if att.marked_by else 'Automated'

        writer.writerow([
            att.id,
            att.event.title,
            att.volunteer.username,
            att.volunteer.get_full_name() or att.volunteer.username,
            att.attendance_date.isoformat(),
            check_in_str,
            check_out_str,
            item['duration_hours'],
            att.get_status_display(),
            marked_by_str,
            att.correction_reason or '',
        ])

    return response


def export_teams_tasks_csv(scoped_events, filters=None):
    """
    Streams CSV containing operational squads and task completion metrics.
    """
    data = get_team_task_reports(scoped_events, filters)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="team_task_reports.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Team ID',
        'Team Name',
        'Event Title',
        'Organization',
        'Team Leads',
        'Member Count',
        'Total Tasks',
        'Completed Tasks',
        'In Progress Tasks',
        'Pending Tasks',
        'Blocked Tasks',
        'Completion Rate (%)',
    ])

    for item in data['team_reports']:
        team = item['team']
        writer.writerow([
            team.id,
            team.name,
            team.event.title,
            team.event.organization.name if team.event.organization else '',
            item['lead_names'],
            item['member_count'],
            item['total_tasks'],
            item['completed_tasks'],
            item['in_progress_tasks'],
            item['pending_tasks'],
            item['blocked_tasks'],
            f"{item['completion_rate']}%",
        ])

    return response


def export_incidents_csv(scoped_events, filters=None):
    """
    Streams CSV containing contingency incidents and resolution metrics.
    """
    data = get_incident_reports(scoped_events, filters)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="incident_reports.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Incident ID',
        'Event Title',
        'Title',
        'Category',
        'Priority',
        'Status',
        'Location Zone',
        'Reported By',
        'Assigned Team',
        'Assigned Responder',
        'Reported At',
        'Resolved At',
        'Resolution Time (Hours)',
    ])

    for item in data['incident_items']:
        inc = item['incident']
        created_str = inc.created_at.strftime('%Y-%m-%d %H:%M:%S') if inc.created_at else ''
        resolved_str = inc.resolved_at.strftime('%Y-%m-%d %H:%M:%S') if inc.resolved_at else ''
        team_str = inc.assigned_team.name if inc.assigned_team else ''
        responder_str = inc.assigned_to.username if inc.assigned_to else ''

        writer.writerow([
            inc.id,
            inc.event.title,
            inc.title,
            inc.get_category_display(),
            inc.get_priority_display(),
            inc.get_status_display(),
            inc.location_zone,
            inc.reported_by.username,
            team_str,
            responder_str,
            created_str,
            resolved_str,
            item['resolution_time_hours'] if item['resolution_time_hours'] is not None else '',
        ])

    return response


def export_personal_summary_csv(user):
    """
    Streams CSV containing the authenticated user's personal volunteer summary.
    """
    summary = get_personal_volunteer_summary(user)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="volunteer_summary_{user.username}.csv"'

    writer = csv.writer(response)
    writer.writerow(['Volunteer Profile', user.get_full_name() or user.username])
    writer.writerow(['Username', user.username])
    writer.writerow(['Email', user.email])
    writer.writerow([])
    writer.writerow(['Key Metrics', 'Value'])
    writer.writerow(['Total Applications', summary['total_applications']])
    writer.writerow(['Approved Applications', summary['approved_applications']])
    writer.writerow(['Total Assignments', summary['total_assignments']])
    writer.writerow(['Completed Assignments', summary['completed_assignments']])
    writer.writerow(['Total Attendance Days', summary['total_attendance']])
    writer.writerow(['Present Days', summary['present_count']])
    writer.writerow(['Late Days', summary['late_count']])
    writer.writerow(['Absent Days', summary['absent_count']])
    writer.writerow(['Total Hours Volunteered', summary['total_hours']])
    writer.writerow(['Total Tasks Assigned', summary['total_tasks']])
    writer.writerow(['Completed Tasks', summary['completed_tasks']])
    writer.writerow(['Task Completion Rate', f"{summary['task_completion_rate']}%"])
    writer.writerow([])
    writer.writerow(['Attendance Date', 'Event', 'Check-In', 'Check-Out', 'Hours', 'Status'])

    for item in summary['attendance_records']:
        att = item['attendance']
        ci = att.check_in_time.strftime('%Y-%m-%d %H:%M') if att.check_in_time else ''
        co = att.check_out_time.strftime('%Y-%m-%d %H:%M') if att.check_out_time else ''
        writer.writerow([
            att.attendance_date.isoformat(),
            att.event.title,
            ci,
            co,
            item['duration_hours'],
            att.get_status_display(),
        ])

    return response
