"""
URL routing configuration for the Organizations module.
"""
from django.urls import path
from . import views

app_name = 'organizations'

urlpatterns = [
    # Organization Core
    path('', views.organization_list_view, name='organization_list'),
    path('create/', views.organization_create_view, name='organization_create'),
    path('<int:pk>/', views.organization_detail_view, name='organization_detail'),
    path('<int:pk>/edit/', views.organization_edit_view, name='organization_edit'),

    # Departments
    path('<int:pk>/departments/', views.department_list_view, name='department_list'),
    path('<int:pk>/departments/add/', views.department_add_view, name='department_add'),
    path('<int:pk>/departments/<int:dept_pk>/edit/', views.department_edit_view, name='department_edit'),

    # Sub-departments
    path('<int:pk>/departments/<int:dept_pk>/subdepartments/add/', views.subdepartment_add_view, name='subdepartment_add'),
    path('<int:pk>/subdepartments/<int:subdept_pk>/edit/', views.subdepartment_edit_view, name='subdepartment_edit'),

    # Clubs
    path('<int:pk>/clubs/', views.club_list_view, name='club_list'),
    path('<int:pk>/clubs/add/', views.club_add_view, name='club_add'),
    path('<int:pk>/clubs/<int:club_pk>/edit/', views.club_edit_view, name='club_edit'),

    # Memberships
    path('<int:pk>/members/', views.membership_list_view, name='membership_list'),
    path('<int:pk>/members/add/', views.membership_add_view, name='membership_add'),
    path('<int:pk>/members/<int:member_pk>/edit/', views.membership_edit_view, name='membership_edit'),
    path('<int:pk>/members/<int:member_pk>/toggle/', views.membership_toggle_status_view, name='membership_toggle_status'),
]
