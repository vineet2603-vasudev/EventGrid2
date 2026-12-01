"""
Seed script to populate EventGrid database with rich, realistic mock data:
- Universal Admin (Superuser)
- Organization Admins & Managers
- Volunteer Students with skills & availability
- Participant Students
- Multiple upcoming events lined up for future dates
- Volunteer applications, assignments, squads (teams), and operational tasks
- Incidents and emergency manpower broadcasts
"""
import os
import django
import datetime

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eventgrid.settings')
django.setup()

from django.contrib.auth.models import User
from django.utils import timezone
from accounts.models import UserProfile
from organizations.models import Organization, Department, Club, Membership
from events.models import Event, EventRegistration
from operations.models import (
    VolunteerApplication,
    VolunteerAssignment,
    VolunteerAvailability,
    Team,
    TeamMembership,
    Task,
    Attendance,
)
from notifications.models import Incident, ManpowerRequest, Notification


def run_seed():
    print("--- Starting EventGrid Mock Data Seeding ---")

    # 1. Universal Admin
    admin_user, created = User.objects.get_or_create(username='admin', defaults={
        'email': 'admin@eventgrid.io',
        'first_name': 'Universal',
        'last_name': 'Administrator',
        'is_staff': True,
        'is_superuser': True,
    })
    admin_user.set_password('Admin@123')
    admin_user.save()
    profile, _ = UserProfile.objects.get_or_create(user=admin_user)
    profile.full_name = "Universal Administrator"
    profile.phone_number = "+1 (555) 000-0001"
    profile.save()
    print("✔ Universal Admin created: admin / Admin@123")

    # 2. Managers
    mgr1, _ = User.objects.get_or_create(username='manager1', defaults={
        'email': 'robert.vance@apex.edu',
        'first_name': 'Robert',
        'last_name': 'Vance',
    })
    mgr1.set_password('Manager@123')
    mgr1.save()
    p1, _ = UserProfile.objects.get_or_create(user=mgr1)
    p1.full_name = "Dr. Robert Vance"
    p1.phone_number = "+1 (555) 100-0002"
    p1.save()

    mgr2, _ = User.objects.get_or_create(username='manager2', defaults={
        'email': 'sarah.jenkins@apex.edu',
        'first_name': 'Sarah',
        'last_name': 'Jenkins',
    })
    mgr2.set_password('Manager@123')
    mgr2.save()
    p2, _ = UserProfile.objects.get_or_create(user=mgr2)
    p2.full_name = "Prof. Sarah Jenkins"
    p2.phone_number = "+1 (555) 100-0003"
    p2.save()
    print("✔ Managers created: manager1, manager2 / Manager@123")

    # 3. Organization, Department, Club
    org, _ = Organization.objects.get_or_create(name="Apex Institute of Technology", defaults={
        'description': "Premier university campus dedicated to engineering, arts, and entrepreneurial research.",
        'organization_type': 'UNIVERSITY',
        'address': "100 Innovation Way, Tech District, CA 94016",
        'contact_email': "events@apex.edu",
    })

    dept_cs, _ = Department.objects.get_or_create(
        organization=org,
        name="Computer Science & Engineering",
        defaults={'description': 'Department of CS and Data Science'}
    )
    dept_mgmt, _ = Department.objects.get_or_create(
        organization=org,
        name="Management & Business",
        defaults={'description': 'School of Business and Event Management'}
    )

    club_acm, _ = Club.objects.get_or_create(
        organization=org,
        name="ACM Student Chapter",
        defaults={'department': dept_cs, 'description': 'Association for Computing Machinery campus chapter'}
    )
    club_robotics, _ = Club.objects.get_or_create(
        organization=org,
        name="Robotics Society",
        defaults={'department': dept_cs, 'description': 'Hardware hacks, drones, and autonomous systems'}
    )
    club_cultural, _ = Club.objects.get_or_create(
        organization=org,
        name="Apex Cultural Council",
        defaults={'description': 'Music, dance, fine arts, and annual campus festivals'}
    )

    # Memberships for Managers
    Membership.objects.get_or_create(organization=org, user=mgr1, defaults={'role': 'ADMIN', 'is_active': True})
    Membership.objects.get_or_create(organization=org, user=mgr2, defaults={'role': 'MANAGER', 'is_active': True})
    print("✔ Organization, Departments, Clubs & Memberships configured.")

    # 4. Student Volunteers
    volunteers_data = [
        ("alex_volunteer", "Alex Rivera", "alex@apex.edu", "+1 555-201-1001", "Registration, Crowd Management, First Aid", "Experienced in campus check-in operations."),
        ("priya_volunteer", "Priya Sharma", "priya@apex.edu", "+1 555-201-1002", "Stage Setup, Audio/Visual, Lighting, Tech Support", "Audio engineer for high school fests and college bands."),
        ("liam_volunteer", "Liam Chen", "liam@apex.edu", "+1 555-201-1003", "Photography, Social Media, Public Relations", "Campus newspaper photo editor."),
        ("maya_volunteer", "Maya Patel", "maya@apex.edu", "+1 555-201-1004", "Logistics, Vendor Coordination, Hospitality", "Coordinated catering and green rooms for past conferences."),
        ("jordan_volunteer", "Jordan Taylor", "jordan@apex.edu", "+1 555-201-1005", "Security, Crowd Control, Parking, Ushering", "Athletics council safety captain."),
        ("emma_volunteer", "Emma Watson", "emma@apex.edu", "+1 555-201-1006", "Stage Management, Emcee, Guest Reception", "Experienced presenter and VIP liaison."),
        ("rohit_volunteer", "Rohit Verma", "rohit@apex.edu", "+1 555-201-1007", "Networking, Hardware, Live Streaming", "Wired auditorium AV and managed YouTube live streams."),
        ("ananya_volunteer", "Ananya Das", "ananya@apex.edu", "+1 555-201-1008", "Help Desk, Information Booth, Translation", "Multilingual student guide for international attendees."),
    ]

    vol_users = {}
    vol_skills = {}
    vol_bios = {}
    for uname, fname, email, phone, skills, bio in volunteers_data:
        u, _ = User.objects.get_or_create(username=uname, defaults={
            'email': email,
            'first_name': fname.split()[0],
            'last_name': fname.split()[-1],
        })
        u.set_password('Volunteer@123')
        u.save()
        p, _ = UserProfile.objects.get_or_create(user=u)
        p.full_name = fname
        p.phone_number = phone
        p.save()
        Membership.objects.get_or_create(organization=org, user=u, defaults={'role': 'MEMBER', 'is_active': True})
        vol_users[uname] = u
        vol_skills[uname] = skills
        vol_bios[uname] = bio

    print(f"✔ {len(vol_users)} Student Volunteers created: (password: Volunteer@123)")

    # 5. Participant Users
    participants_data = [
        ("student_sam", "Sam Wilson", "sam.wilson@apex.edu"),
        ("student_lisa", "Lisa Ray", "lisa.ray@apex.edu"),
        ("student_david", "David Miller", "david.miller@apex.edu"),
        ("student_sophia", "Sophia Martinez", "sophia.m@apex.edu"),
    ]
    part_users = {}
    for uname, fname, email in participants_data:
        u, _ = User.objects.get_or_create(username=uname, defaults={
            'email': email,
            'first_name': fname.split()[0],
            'last_name': fname.split()[-1],
        })
        u.set_password('Student@123')
        u.save()
        p, _ = UserProfile.objects.get_or_create(user=u)
        p.full_name = fname
        p.save()
        part_users[uname] = u
    print(f"✔ {len(part_users)} Participant Attendees created: (password: Student@123)")

    # 6. Upcoming Events Lined Up
    today = datetime.date.today()
    events_data = [
        {
            'title': "Apex National Hackathon 2026",
            'category': 'TECHNICAL',
            'venue': "Turing Hall & Advanced Computing Labs",
            'start_date': today + datetime.timedelta(days=4),
            'end_date': today + datetime.timedelta(days=6),
            'start_time': datetime.time(9, 0),
            'end_time': datetime.time(18, 0),
            'club': club_acm,
            'dept': dept_cs,
            'description': "48-hour national hackathon challenging student innovators to build AI-powered solutions for real-world sustainability and health challenges.",
            'max_participants': 250,
        },
        {
            'title': "Apex Cultural Symphony & Gala Fest",
            'category': 'CULTURAL',
            'venue': "Open Air Grand Amphitheatre",
            'start_date': today + datetime.timedelta(days=10),
            'end_date': today + datetime.timedelta(days=12),
            'start_time': datetime.time(14, 0),
            'end_time': datetime.time(22, 0),
            'club': club_cultural,
            'dept': None,
            'description': "Annual signature cultural extravaganza showcasing inter-university music concerts, choreography battles, theatrical drama, and street arts.",
            'max_participants': 800,
        },
        {
            'title': "Autonomous Robotics & Drone Expo",
            'category': 'WORKSHOP',
            'venue': "Robotics Arena & Mechatronics Lab",
            'start_date': today + datetime.timedelta(days=16),
            'end_date': today + datetime.timedelta(days=17),
            'start_time': datetime.time(10, 0),
            'end_time': datetime.time(17, 0),
            'club': club_robotics,
            'dept': dept_cs,
            'description': "Hands-on workshops, robot combat demonstrations, and drone agility showcases featuring industry researchers.",
            'max_participants': 180,
        },
        {
            'title': "Winter Inter-Collegiate Athletics Meet",
            'category': 'SPORTS',
            'venue': "University Olympic Stadium",
            'start_date': today + datetime.timedelta(days=22),
            'end_date': today + datetime.timedelta(days=24),
            'start_time': datetime.time(8, 0),
            'end_time': datetime.time(18, 0),
            'club': None,
            'dept': None,
            'description': "Track and field tournaments, football championships, basketball finals, and student athletic awards.",
            'max_participants': 500,
        },
        {
            'title': "Global Tech Careers & Alumni Summit",
            'category': 'CONFERENCE',
            'venue': "Apex Convention Center, Main Hall",
            'start_date': today + datetime.timedelta(days=28),
            'end_date': today + datetime.timedelta(days=29),
            'start_time': datetime.time(9, 30),
            'end_time': datetime.time(17, 30),
            'club': None,
            'dept': dept_mgmt,
            'description': "Connecting graduating seniors with global tech recruiters, alumni leaders, and venture capitalists.",
            'max_participants': 600,
        },
    ]

    events = []
    for ed in events_data:
        ev, _ = Event.objects.get_or_create(
            organization=org,
            title=ed['title'],
            defaults={
                'created_by': mgr1,
                'category': ed['category'],
                'venue': ed['venue'],
                'start_date': ed['start_date'],
                'end_date': ed['end_date'],
                'start_time': ed['start_time'],
                'end_time': ed['end_time'],
                'organizer_club': ed['club'],
                'department': ed['dept'],
                'description': ed['description'],
                'max_participants': ed['max_participants'],
                'status': 'PUBLISHED',
                'visibility': 'PUBLIC',
                'registration_required': True,
                'registration_start': timezone.now() - datetime.timedelta(days=5),
                'registration_deadline': timezone.now() + datetime.timedelta(days=3),
            }
        )
        events.append(ev)
    print(f"✔ {len(events)} Upcoming events created and published.")

    # 7. Volunteer Availability Slots
    for uname, u in vol_users.items():
        for d_offset in [4, 5, 10, 11, 16, 22]:
            slot_date = today + datetime.timedelta(days=d_offset)
            VolunteerAvailability.objects.get_or_create(
                volunteer=u,
                date=slot_date,
                start_time=datetime.time(8, 0),
                end_time=datetime.time(20, 0),
                defaults={
                    'availability_status': 'AVAILABLE',
                    'notes': 'Ready for full-shift duty.'
                }
            )
    print("✔ Volunteer availability schedules logged.")

    # 8. Volunteer Applications & Official Assignments
    # Event 1: Hackathon
    hackathon = events[0]
    assigned_roles_ev1 = [
        ("priya_volunteer", "Audio/Visual Tech Lead", "APPROVED"),
        ("alex_volunteer", "Registration Gate Lead", "APPROVED"),
        ("liam_volunteer", "Media & Live Stream", "APPROVED"),
        ("maya_volunteer", "Catering & Snacks Lead", "APPROVED"),
        ("rohit_volunteer", "Network Cable Setup", "APPROVED"),
        ("ananya_volunteer", "Help Desk Operator", "PENDING"),
    ]

    for uname, role, app_status in assigned_roles_ev1:
        u = vol_users[uname]
        app, _ = VolunteerApplication.objects.get_or_create(
            event=hackathon,
            volunteer=u,
            defaults={
                'preferred_role': role,
                'skills': vol_skills[uname],
                'experience': vol_bios[uname],
                'status': app_status,
                'reviewed_by': mgr1 if app_status == 'APPROVED' else None,
                'reviewed_at': timezone.now() if app_status == 'APPROVED' else None,
            }
        )
        if app_status == 'APPROVED':
            VolunteerAssignment.objects.get_or_create(
                event=hackathon,
                volunteer=u,
                assigned_role=role,
                defaults={
                    'assigned_by': mgr1,
                    'start_date': hackathon.start_date,
                    'end_date': hackathon.end_date,
                    'start_time': hackathon.start_time,
                    'end_time': hackathon.end_time,
                    'status': 'CONFIRMED',
                }
            )

    # Event 2: Cultural Gala
    cultural = events[1]
    assigned_roles_ev2 = [
        ("emma_volunteer", "Stage Manager & Emcee", "APPROVED"),
        ("jordan_volunteer", "Crowd & Gate Security", "APPROVED"),
        ("alex_volunteer", "VIP Escort & Badging", "APPROVED"),
        ("maya_volunteer", "Green Room Hospitality", "APPROVED"),
        ("priya_volunteer", "Sound System Check", "PENDING"),
    ]

    for uname, role, app_status in assigned_roles_ev2:
        u = vol_users[uname]
        app, _ = VolunteerApplication.objects.get_or_create(
            event=cultural,
            volunteer=u,
            defaults={
                'preferred_role': role,
                'skills': vol_skills[uname],
                'experience': vol_bios[uname],
                'status': app_status,
                'reviewed_by': mgr2 if app_status == 'APPROVED' else None,
                'reviewed_at': timezone.now() if app_status == 'APPROVED' else None,
            }
        )
        if app_status == 'APPROVED':
            VolunteerAssignment.objects.get_or_create(
                event=cultural,
                volunteer=u,
                assigned_role=role,
                defaults={
                    'assigned_by': mgr2,
                    'start_date': cultural.start_date,
                    'end_date': cultural.end_date,
                    'start_time': cultural.start_time,
                    'end_time': cultural.end_time,
                    'status': 'CONFIRMED',
                }
            )

    print("✔ Volunteer applications and confirmed assignments linked.")

    # 9. Operational Squads (Teams) and Granular Tasks
    # Team 1: Hackathon Tech Squad
    t_tech, _ = Team.objects.get_or_create(
        event=hackathon,
        name="Tech Infrastructure Squad",
        defaults={
            'description': "Responsible for high-speed Wi-Fi, power distribution, projector feeds, and server uptime.",
            'team_lead': vol_users['priya_volunteer'],
            'is_active': True,
        }
    )
    TeamMembership.objects.get_or_create(team=t_tech, volunteer=vol_users['priya_volunteer'], defaults={'role': 'TEAM_LEAD'})
    TeamMembership.objects.get_or_create(team=t_tech, volunteer=vol_users['rohit_volunteer'], defaults={'role': 'TEAM_MEMBER'})
    TeamMembership.objects.get_or_create(team=t_tech, volunteer=vol_users['liam_volunteer'], defaults={'role': 'TEAM_MEMBER'})

    Task.objects.get_or_create(
        event=hackathon,
        team=t_tech,
        title="Deploy 50 Extension Power Strips in Turing Lab",
        defaults={
            'description': "Distribute heavy-duty surge protectors across all 30 hacker team benches.",
            'priority': 'HIGH',
            'status': 'COMPLETED',
            'assigned_to': vol_users['rohit_volunteer'],
            'assigned_by': mgr1,
            'due_date': hackathon.start_date,
        }
    )
    Task.objects.get_or_create(
        event=hackathon,
        team=t_tech,
        title="Test YouTube Live Stream & Audio Mixer Ingest",
        defaults={
            'description': "Connect Sony 4K cameras to OBS and check crisp lavalier mic audio levels.",
            'priority': 'URGENT',
            'status': 'IN_PROGRESS',
            'assigned_to': vol_users['liam_volunteer'],
            'assigned_by': vol_users['priya_volunteer'],
            'due_date': hackathon.start_date,
        }
    )
    Task.objects.get_or_create(
        event=hackathon,
        team=t_tech,
        title="Configure Dedicated Hacker VLAN Wi-Fi SSID",
        defaults={
            'description': "Provide 1 Gbps low-latency isolated network for participating hackathon teams.",
            'priority': 'HIGH',
            'status': 'PENDING',
            'assigned_to': vol_users['rohit_volunteer'],
            'assigned_by': vol_users['priya_volunteer'],
            'due_date': hackathon.start_date,
        }
    )

    # Team 2: Hackathon Registration & Gate
    t_gate, _ = Team.objects.get_or_create(
        event=hackathon,
        name="Gate & Check-in Squad",
        defaults={
            'description': "Participant badge verification, lanyard distribution, and swag bag handout.",
            'team_lead': vol_users['alex_volunteer'],
            'is_active': True,
        }
    )
    TeamMembership.objects.get_or_create(team=t_gate, volunteer=vol_users['alex_volunteer'], defaults={'role': 'TEAM_LEAD'})
    TeamMembership.objects.get_or_create(team=t_gate, volunteer=vol_users['maya_volunteer'], defaults={'role': 'TEAM_MEMBER'})

    Task.objects.get_or_create(
        event=hackathon,
        team=t_gate,
        title="Print 250 Participant NFC Badges & Lanyards",
        defaults={
            'description': "Verify attendee name spellings and alphabetize badges in registration trays.",
            'priority': 'HIGH',
            'status': 'COMPLETED',
            'assigned_to': vol_users['alex_volunteer'],
            'assigned_by': mgr1,
            'due_date': hackathon.start_date,
        }
    )
    Task.objects.get_or_create(
        event=hackathon,
        team=t_gate,
        title="Setup QR Code Scanner Tablets at Entry Desks",
        defaults={
            'description': "Mount 4 iPads on stands and ensure EventGrid check-in console is loaded.",
            'priority': 'MEDIUM',
            'status': 'PENDING',
            'assigned_to': vol_users['maya_volunteer'],
            'assigned_by': vol_users['alex_volunteer'],
            'due_date': hackathon.start_date,
        }
    )

    # Team 3: Cultural Stage Squad
    t_stage, _ = Team.objects.get_or_create(
        event=cultural,
        name="Stage & Performance Production",
        defaults={
            'description': "Coordinate artist green rooms, stage cues, lighting trusses, and backstage line-ups.",
            'team_lead': vol_users['emma_volunteer'],
            'is_active': True,
        }
    )
    TeamMembership.objects.get_or_create(team=t_stage, volunteer=vol_users['emma_volunteer'], defaults={'role': 'TEAM_LEAD'})
    TeamMembership.objects.get_or_create(team=t_stage, volunteer=vol_users['maya_volunteer'], defaults={'role': 'TEAM_MEMBER'})

    print("✔ Operational Teams and Tasks created.")

    # 10. Operational Incidents & Manpower Broadcasts
    Incident.objects.get_or_create(
        event=hackathon,
        title="Projector B HDMI Switcher Flickering",
        defaults={
            'reported_by': vol_users['liam_volunteer'],
            'category': 'TECHNICAL',
            'location_zone': "Turing Auditorium, Stage Left",
            'priority': 'MEDIUM',
            'status': 'ASSIGNED',
            'assigned_team': t_tech,
            'assigned_to': vol_users['rohit_volunteer'],
            'description': "Main display output drops signal intermittently when switching between keynote laptops.",
        }
    )
    Incident.objects.get_or_create(
        event=hackathon,
        title="Water Dispenser Leak in Common Lobby",
        defaults={
            'reported_by': vol_users['alex_volunteer'],
            'category': 'LOGISTICS',
            'location_zone': "Lobby East Entrance",
            'priority': 'LOW',
            'status': 'RESOLVED',
            'assigned_to': vol_users['maya_volunteer'],
            'description': "Slight puddle forming near entrance carpet. Janitorial staff dispatched and resolved.",
        }
    )

    ManpowerRequest.objects.get_or_create(
        event=hackathon,
        required_role="Emergency Registration Desk Staff",
        defaults={
            'requested_by': mgr1,
            'location_zone': "Auditorium Main Lobby",
            'quantity': 2,
            'priority': 'HIGH',
            'status': 'OPEN',
            'reporting_date': hackathon.start_date,
            'reporting_time': datetime.time(8, 30),
            'end_time': datetime.time(12, 30),
            'description': "Large bus arrivals expected early morning. Need 2 extra student volunteers to speed up QR ticket check-ins.",
        }
    )
    print("✔ Incidents and Emergency Manpower Broadcasts posted.")

    # 11. Event Participant Registrations (Attendees)
    for ev in events[:3]:
        for uname, u in part_users.items():
            EventRegistration.objects.get_or_create(
                event=ev,
                participant=u,
                defaults={
                    'status': 'REGISTERED',
                    'notes': 'Attending opening keynote and workshop tracks.',
                }
            )
    print("✔ Student participant event passes registered.")

    # 12. Notifications
    Notification.objects.get_or_create(
        recipient=vol_users['priya_volunteer'],
        title="Assigned to Tech Infrastructure Squad",
        defaults={
            'message': f"You have been designated as Team Lead for the Tech Infrastructure Squad at {hackathon.title}.",
            'notification_type': 'ASSIGNMENT',
            'related_event': hackathon,
            'is_read': False,
        }
    )
    Notification.objects.get_or_create(
        recipient=mgr1,
        title="Incident Reported: Projector B HDMI Switcher Flickering",
        defaults={
            'message': "A technical incident was logged at Turing Auditorium, Stage Left.",
            'notification_type': 'INCIDENT',
            'related_event': hackathon,
            'is_read': False,
        }
    )

    # 13. Attendance Check-in Records
    for assign in VolunteerAssignment.objects.filter(event=hackathon)[:3]:
        Attendance.objects.get_or_create(
            event=hackathon,
            volunteer=assign.volunteer,
            volunteer_assignment=assign,
            attendance_date=assign.start_date,
            defaults={
                'status': 'PRESENT',
                'check_in_time': timezone.now() - datetime.timedelta(hours=2),
                'marked_by': mgr1,
                'correction_reason': 'Verified on-site by Event Director during setup shift.',
            }
        )
    print("✔ Volunteer attendance check-ins seeded.")

    print("\n=======================================================")
    print("🎉 MOCK DATABASE SUCCESSFULLY POPULATED!")
    print("=======================================================")


if __name__ == '__main__':
    run_seed()
