"""
URL routing configuration for the Accounts module.
"""
from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    # Registration & Authentication
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # User Profile
    path('profile/', views.profile_view, name='profile'),
    path('profile/edit/', views.edit_profile_view, name='edit_profile'),

    # Password Management
    path('password/change/', views.change_password_view, name='change_password'),
]
