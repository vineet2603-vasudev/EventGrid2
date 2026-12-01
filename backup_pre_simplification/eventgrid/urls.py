"""
URL configuration for eventgrid project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect, render
from django.urls import path, include
from accounts.views import dashboard_view


def landing_view(request):
    """
    Public marketing landing page for EventGrid.
    """
    return render(request, 'landing.html')


def root_redirect(request):
    """
    Root URL routing: if authenticated, redirect to dashboard; otherwise show landing page.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'landing.html')


# Main routing configuration
urlpatterns = [
    # Built-in Django administrative interface
    path('admin/', admin.site.urls),

    # Public landing page
    path('landing/', landing_view, name='landing'),

    # Accounts & Authentication module
    path('accounts/', include('accounts.urls')),

    # Organization Management module
    path('organizations/', include('organizations.urls')),

    # Event Management module
    path('events/', include('events.urls')),

    # Operations (Volunteer Management) module
    path('operations/', include('operations.urls')),

    # Notification & Incident Management module
    path('', include('notifications.urls')),

    # ML-based Volunteer Recommendation System
    path('recommendations/', include('recommendations.urls')),

    # Reports & Analytics module
    path('reports/', include('reports.urls')),

    # Primary user dashboard
    path('dashboard/', dashboard_view, name='dashboard'),

    # Root redirect
    path('', root_redirect, name='root'),
]

# Serve media files during local development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

