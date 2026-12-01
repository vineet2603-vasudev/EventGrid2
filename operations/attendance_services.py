"""
Service layer for Attendance Management in EventGrid.
Implements check-in validation, check-out processing, automatic status assignment, and absent generation.
"""
import datetime
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import (
    Attendance,
    VolunteerAssignment,
    ATTENDANCE_CHECKIN_EARLY_MINUTES,
)


def get_assignment_window(assignment):
    """
    Computes (window_start_dt, scheduled_start_dt, scheduled_end_dt, window_end_dt)
    for a volunteer assignment using timezone-aware or event-local datetimes.
    """
    s_date = assignment.start_date
    if isinstance(s_date, str):
        s_date = datetime.date.fromisoformat(s_date)

    e_date = assignment.end_date or s_date
    if isinstance(e_date, str):
        e_date = datetime.date.fromisoformat(e_date)

    s_time = assignment.start_time
    if isinstance(s_time, str):
        s_time = datetime.time.fromisoformat(s_time)

    e_time = assignment.end_time
    if isinstance(e_time, str):
        e_time = datetime.time.fromisoformat(e_time)

    scheduled_start_dt = datetime.datetime.combine(s_date, s_time)
    scheduled_end_dt = datetime.datetime.combine(e_date, e_time)

    if timezone.is_aware(timezone.now()):
        tz = timezone.get_current_timezone()
        if timezone.is_naive(scheduled_start_dt):
            scheduled_start_dt = timezone.make_aware(scheduled_start_dt, tz)
        if timezone.is_naive(scheduled_end_dt):
            scheduled_end_dt = timezone.make_aware(scheduled_end_dt, tz)

    # Check-in opens 30 minutes before scheduled start
    window_start_dt = scheduled_start_dt - datetime.timedelta(minutes=ATTENDANCE_CHECKIN_EARLY_MINUTES)
    # Window closes 60 minutes after scheduled assignment end
    window_end_dt = scheduled_end_dt + datetime.timedelta(minutes=60)

    return window_start_dt, scheduled_start_dt, scheduled_end_dt, window_end_dt


def check_in_volunteer(assignment, user, current_dt=None):
    """
    Processes volunteer check-in for an active assignment.
    Determines status (PRESENT or LATE) and creates/updates the Attendance record.
    """
    if current_dt is None:
        current_dt = timezone.now()

    # 1. Assignment owner check
    if assignment.volunteer_id != user.id and not user.is_superuser:
        raise ValidationError("You can check in only for your own event assignments.")

    # 2. Assignment status check
    if assignment.status not in ['ASSIGNED', 'CONFIRMED']:
        raise ValidationError(f"Cannot check in: Assignment status is '{assignment.get_status_display()}'.")

    # 3. Schedule & timing checks
    window_start_dt, scheduled_start_dt, scheduled_end_dt, window_end_dt = get_assignment_window(assignment)

    # Date check
    current_date = current_dt.date() if hasattr(current_dt, 'date') else current_dt
    if not (assignment.start_date <= current_date <= (assignment.end_date or assignment.start_date)):
        raise ValidationError(
            f"Check-in allowed only on the scheduled date ({assignment.start_date.strftime('%b %d, %Y')})."
        )

    # Window checks
    if current_dt < window_start_dt:
        raise ValidationError(
            f"Check-in is not yet open. It opens at {window_start_dt.strftime('%H:%M')} "
            f"({ATTENDANCE_CHECKIN_EARLY_MINUTES} minutes before scheduled duty start)."
        )

    if current_dt > window_end_dt:
        raise ValidationError(
            f"The attendance window for this duty has closed (closed at {window_end_dt.strftime('%H:%M')})."
        )

    # 4. Check for existing record
    attendance, created = Attendance.objects.get_or_create(
        volunteer_assignment=assignment,
        attendance_date=current_date,
        defaults={
            'event': assignment.event,
            'volunteer': assignment.volunteer,
        }
    )

    if attendance.check_in_time is not None:
        raise ValidationError(
            f"You have already checked in at {attendance.check_in_time.strftime('%H:%M:%S')}."
        )

    # 5. Status logic: On-time vs Late
    if current_dt <= scheduled_start_dt:
        status = 'PRESENT'
    else:
        status = 'LATE'

    attendance.check_in_time = current_dt
    attendance.status = status
    attendance.save()
    return attendance


def check_out_volunteer(assignment, user, current_dt=None):
    """
    Processes volunteer check-out for an assignment where check-in was previously recorded.
    """
    if current_dt is None:
        current_dt = timezone.now()

    # 1. Assignment owner check
    if assignment.volunteer_id != user.id and not user.is_superuser:
        raise ValidationError("You can check out only for your own event assignments.")

    # 2. Status check
    if assignment.status not in ['ASSIGNED', 'CONFIRMED']:
        raise ValidationError(f"Cannot check out: Assignment status is '{assignment.get_status_display()}'.")

    current_date = current_dt.date() if hasattr(current_dt, 'date') else current_dt

    try:
        attendance = Attendance.objects.get(
            volunteer_assignment=assignment,
            attendance_date=current_date
        )
    except Attendance.DoesNotExist:
        raise ValidationError("Cannot check out without an existing check-in.")

    if not attendance.check_in_time:
        raise ValidationError("Cannot check out without an existing check-in record.")

    if attendance.check_out_time is not None:
        raise ValidationError(
            f"You have already checked out at {attendance.check_out_time.strftime('%H:%M:%S')}."
        )

    if current_dt <= attendance.check_in_time:
        raise ValidationError("Check-out time must be after check-in time.")

    attendance.check_out_time = current_dt
    attendance.save()
    return attendance


def generate_absent_records(event, target_date=None, manager_user=None):
    """
    Generates ABSENT attendance records for active assignments whose attendance window has closed
    without a recorded check-in. Preserves existing Present, Late, or manually corrected records.
    """
    if target_date is None:
        target_date = timezone.now().date()

    now_dt = timezone.now()
    active_assignments = VolunteerAssignment.objects.filter(
        event=event,
        status__in=['ASSIGNED', 'CONFIRMED'],
        start_date__lte=target_date,
        end_date__gte=target_date
    )

    absent_count = 0
    for assignment in active_assignments:
        _, _, _, window_end_dt = get_assignment_window(assignment)

        # Only generate absent if the window has actually closed
        if now_dt >= window_end_dt:
            attendance = Attendance.objects.filter(
                volunteer_assignment=assignment,
                attendance_date=target_date
            ).first()

            if attendance is None:
                Attendance.objects.create(
                    event=event,
                    volunteer=assignment.volunteer,
                    volunteer_assignment=assignment,
                    attendance_date=target_date,
                    status='ABSENT'
                )
                absent_count += 1
            elif attendance.status == 'NOT_MARKED' and not attendance.marked_by:
                attendance.status = 'ABSENT'
                attendance.save()
                absent_count += 1

    return absent_count
