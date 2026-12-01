"""
URL configuration for EventGrid project.
Simplified into core modules supporting the 4 roles:
- Accounts & Authentication (accounts/)
- Event Management & Student Registration (events/)
- Volunteer Assignments, Availability & Attendance (operations/)
- Unified Workspace Dashboard (dashboard/)
- Public Landing & Explore (/, landing/)
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect, render
from django.urls import path, include
from accounts.views import dashboard_view
from events.views import landing_page_view


urlpatterns = [
    # Built-in Django administrative interface
    path('admin/', admin.site.urls),

    # Accounts & Authentication module
    path('accounts/', include('accounts.urls')),

    # Event Management & Registration module
    path('events/', include('events.urls')),

    # Operations: Volunteer Assignments, Availability, and Attendance module
    path('operations/', include('operations.urls')),

    # Primary user dashboard (role-specific: Admin, Manager, Volunteer, Student)
    path('dashboard/', dashboard_view, name='dashboard'),

    # Public landing page (Home)
    path('landing/', landing_page_view, name='landing'),

    # Root URL: Public Landing Page
    path('', landing_page_view, name='root'),
]

# Serve media files during local development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
