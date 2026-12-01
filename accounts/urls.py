"""
URL routing configuration for the Accounts module in EventGrid.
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

    # Workspace Dashboard
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # Admin: User Management
    path('users/', views.user_list_view, name='user_list'),
    path('admin/users/', views.user_list_view, name='admin_user_list'),
    path('users/<int:user_id>/edit/', views.user_edit_view, name='user_edit'),
    path('admin/users/<int:user_id>/edit/', views.user_edit_view, name='admin_user_edit'),
    path('users/<int:user_id>/delete/', views.user_delete_view, name='user_delete'),
    path('admin/users/<int:user_id>/delete/', views.user_delete_view, name='admin_user_delete'),

    # Admin: Manager Management
    path('managers/', views.manager_list_view, name='manager_list'),
    path('admin/managers/', views.manager_list_view, name='admin_manager_list'),
    path('managers/create/', views.manager_create_view, name='manager_create'),
    path('admin/managers/create/', views.manager_create_view, name='admin_manager_create'),

    # Admin & Manager: Volunteer Management
    path('volunteers/', views.volunteer_list_view, name='volunteer_list'),
    path('admin/volunteers/', views.volunteer_list_view, name='admin_volunteer_list'),
    path('volunteers/create/', views.volunteer_create_view, name='volunteer_create'),
    path('admin/volunteers/create/', views.volunteer_create_view, name='admin_volunteer_create'),

    # Admin: Student Management
    path('students/', views.student_list_view, name='student_list'),
    path('admin/students/', views.student_list_view, name='admin_student_list'),
]
