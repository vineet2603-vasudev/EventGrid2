"""
Views for the Organization Management Module in EventGrid.
Handles organization CRUD, department/sub-department management, club operations, and membership administration.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect, get_object_or_404
from .models import Organization, Department, SubDepartment, Club, Membership
from .forms import (
    OrganizationForm,
    DepartmentForm,
    SubDepartmentForm,
    ClubForm,
    MembershipForm,
    MembershipEditForm,
)
from .permissions import can_manage_org, is_org_admin


# ==============================================================================
# Organization Views
# ==============================================================================

def organization_list_view(request):
    """
    List all registered organizations in EventGrid.
    """
    organizations = Organization.objects.all().prefetch_related('departments', 'clubs', 'memberships')
    user_memberships = []
    if request.user.is_authenticated:
        user_memberships = Membership.objects.filter(user=request.user, is_active=True).select_related('organization', 'club')

    return render(request, 'organizations/organization_list.html', {
        'organizations': organizations,
        'user_memberships': user_memberships,
    })


def organization_detail_view(request, pk):
    """
    Display comprehensive details of an organization including departments, clubs, and member summary.
    """
    organization = get_object_or_404(
        Organization.objects.prefetch_related('departments__sub_departments', 'clubs', 'memberships__user'),
        pk=pk
    )
    can_manage = can_manage_org(request.user, organization)
    is_admin = is_org_admin(request.user, organization)

    # User's role in this specific organization if logged in
    user_role = None
    if request.user.is_authenticated:
        user_membership = Membership.objects.filter(
            user=request.user,
            organization=organization,
            is_active=True
        ).first()
        if user_membership:
            user_role = user_membership.get_role_display()

    return render(request, 'organizations/organization_detail.html', {
        'organization': organization,
        'can_manage': can_manage,
        'is_admin': is_admin,
        'user_role': user_role,
        'departments_count': organization.departments.count(),
        'clubs_count': organization.clubs.count(),
        'members_count': organization.memberships.filter(is_active=True).count(),
    })


@login_required
def organization_create_view(request):
    """
    Create a new organization.
    The creator is automatically enrolled as an active Organization Admin.
    """
    if request.method == 'POST':
        form = OrganizationForm(request.POST)
        if form.is_valid():
            organization = form.save()
            # Assign creator as Organization Admin
            Membership.objects.create(
                user=request.user,
                organization=organization,
                role='ADMIN',
                is_active=True
            )
            messages.success(request, f'Organization "{organization.name}" was successfully registered!')
            return redirect('organizations:organization_detail', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = OrganizationForm()

    return render(request, 'organizations/organization_form.html', {
        'form': form,
        'title': 'Create an Organization',
        'is_edit': False,
    })


@login_required
def organization_edit_view(request, pk):
    """
    Edit an existing organization's details.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have administrative permissions to edit this organization.")

    if request.method == 'POST':
        form = OrganizationForm(request.POST, instance=organization)
        if form.is_valid():
            form.save()
            messages.success(request, f'Organization "{organization.name}" details updated successfully.')
            return redirect('organizations:organization_detail', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = OrganizationForm(instance=organization)

    return render(request, 'organizations/organization_form.html', {
        'form': form,
        'organization': organization,
        'title': f'Edit {organization.name}',
        'is_edit': True,
    })


# ==============================================================================
# Department & SubDepartment Views
# ==============================================================================

def department_list_view(request, pk):
    """
    View all departments and their child sub-departments for an organization.
    """
    organization = get_object_or_404(Organization, pk=pk)
    departments = organization.departments.prefetch_related('sub_departments', 'clubs').all()
    can_manage = can_manage_org(request.user, organization)

    return render(request, 'organizations/department_list.html', {
        'organization': organization,
        'departments': departments,
        'can_manage': can_manage,
    })


@login_required
def department_add_view(request, pk):
    """
    Add a new department under an organization.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to add departments to this organization.")

    if request.method == 'POST':
        form = DepartmentForm(organization=organization, data=request.POST)
        if form.is_valid():
            department = form.save(commit=False)
            department.organization = organization
            department.save()
            messages.success(request, f'Department "{department.name}" added successfully.')
            return redirect('organizations:department_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = DepartmentForm(organization=organization)

    return render(request, 'organizations/department_form.html', {
        'form': form,
        'organization': organization,
        'title': f'Add Department to {organization.name}',
        'is_edit': False,
    })


@login_required
def department_edit_view(request, pk, dept_pk):
    """
    Edit an existing department.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    department = get_object_or_404(Department, pk=dept_pk, organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to edit this department.")

    if request.method == 'POST':
        form = DepartmentForm(organization=organization, data=request.POST, instance=department)
        if form.is_valid():
            form.save()
            messages.success(request, f'Department "{department.name}" updated successfully.')
            return redirect('organizations:department_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = DepartmentForm(organization=organization, instance=department)

    return render(request, 'organizations/department_form.html', {
        'form': form,
        'organization': organization,
        'department': department,
        'title': f'Edit {department.name}',
        'is_edit': True,
    })


@login_required
def subdepartment_add_view(request, pk, dept_pk):
    """
    Add a sub-department under a parent department.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    department = get_object_or_404(Department, pk=dept_pk, organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to add sub-departments to this organization.")

    if request.method == 'POST':
        form = SubDepartmentForm(department=department, data=request.POST)
        if form.is_valid():
            subdepartment = form.save(commit=False)
            subdepartment.department = department
            subdepartment.save()
            messages.success(request, f'Sub-department "{subdepartment.name}" created under {department.name}.')
            return redirect('organizations:department_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = SubDepartmentForm(department=department)

    return render(request, 'organizations/subdepartment_form.html', {
        'form': form,
        'organization': organization,
        'department': department,
        'title': f'Add Sub-Department to {department.name}',
        'is_edit': False,
    })


@login_required
def subdepartment_edit_view(request, pk, subdept_pk):
    """
    Edit an existing sub-department.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    subdepartment = get_object_or_404(SubDepartment, pk=subdept_pk, department__organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to edit this sub-department.")

    if request.method == 'POST':
        form = SubDepartmentForm(department=subdepartment.department, data=request.POST, instance=subdepartment)
        if form.is_valid():
            form.save()
            messages.success(request, f'Sub-department "{subdepartment.name}" updated successfully.')
            return redirect('organizations:department_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = SubDepartmentForm(department=subdepartment.department, instance=subdepartment)

    return render(request, 'organizations/subdepartment_form.html', {
        'form': form,
        'organization': organization,
        'department': subdepartment.department,
        'subdepartment': subdepartment,
        'title': f'Edit {subdepartment.name}',
        'is_edit': True,
    })


# ==============================================================================
# Club Views
# ==============================================================================

def club_list_view(request, pk):
    """
    List all clubs (Central and Departmental) associated with an organization.
    """
    organization = get_object_or_404(Organization, pk=pk)
    clubs = organization.clubs.select_related('department', 'sub_department').all()
    can_manage = can_manage_org(request.user, organization)

    return render(request, 'organizations/club_list.html', {
        'organization': organization,
        'clubs': clubs,
        'can_manage': can_manage,
    })


@login_required
def club_add_view(request, pk):
    """
    Add a new club (Central or Departmental) to an organization.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to add clubs to this organization.")

    if request.method == 'POST':
        form = ClubForm(organization=organization, data=request.POST)
        if form.is_valid():
            club = form.save(commit=False)
            club.organization = organization
            club.save()
            messages.success(request, f'Club "{club.name}" added successfully.')
            return redirect('organizations:club_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = ClubForm(organization=organization)

    return render(request, 'organizations/club_form.html', {
        'form': form,
        'organization': organization,
        'title': f'Add Club to {organization.name}',
        'is_edit': False,
    })


@login_required
def club_edit_view(request, pk, club_pk):
    """
    Edit an existing club.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    club = get_object_or_404(Club, pk=club_pk, organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to edit this club.")

    if request.method == 'POST':
        form = ClubForm(organization=organization, data=request.POST, instance=club)
        if form.is_valid():
            form.save()
            messages.success(request, f'Club "{club.name}" updated successfully.')
            return redirect('organizations:club_list', pk=organization.pk)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = ClubForm(organization=organization, instance=club)

    return render(request, 'organizations/club_form.html', {
        'form': form,
        'organization': organization,
        'club': club,
        'title': f'Edit {club.name}',
        'is_edit': True,
    })


# ==============================================================================
# Membership Views
# ==============================================================================

def membership_list_view(request, pk):
    """
    View all members and their roles across the organization and its clubs.
    """
    organization = get_object_or_404(Organization, pk=pk)
    memberships = organization.memberships.select_related('user__profile', 'department', 'club').all()
    can_manage = can_manage_org(request.user, organization)

    return render(request, 'organizations/membership_list.html', {
        'organization': organization,
        'memberships': memberships,
        'can_manage': can_manage,
    })


@login_required
def membership_add_view(request, pk):
    """
    Assign a user a role/membership within the organization or a specific club.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to manage memberships in this organization.")

    if request.method == 'POST':
        form = MembershipForm(organization=organization, data=request.POST)
        if form.is_valid():
            membership = form.save(commit=False)
            membership.organization = organization
            try:
                membership.save()
                messages.success(request, f'Added {membership.user.username} as {membership.get_role_display()} successfully.')
                return redirect('organizations:membership_list', pk=organization.pk)
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = MembershipForm(organization=organization)

    return render(request, 'organizations/membership_form.html', {
        'form': form,
        'organization': organization,
        'title': f'Add Member to {organization.name}',
        'is_edit': False,
    })


@login_required
def membership_edit_view(request, pk, member_pk):
    """
    Update an existing member's role or department/club assignment.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    membership = get_object_or_404(Membership, pk=member_pk, organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to edit memberships in this organization.")

    if request.method == 'POST':
        form = MembershipEditForm(organization=organization, data=request.POST, instance=membership)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f'Updated membership for {membership.user.username}.')
                return redirect('organizations:membership_list', pk=organization.pk)
            except Exception as e:
                form.add_error(None, str(e))
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = MembershipEditForm(organization=organization, instance=membership)

    return render(request, 'organizations/membership_form.html', {
        'form': form,
        'organization': organization,
        'membership': membership,
        'title': f'Edit Membership: {membership.user.username}',
        'is_edit': True,
    })


@login_required
def membership_toggle_status_view(request, pk, member_pk):
    """
    Activate or deactivate a user's membership.
    Restricted to Organization Admins and Managers.
    """
    organization = get_object_or_404(Organization, pk=pk)
    membership = get_object_or_404(Membership, pk=member_pk, organization=organization)

    if not can_manage_org(request.user, organization):
        raise PermissionDenied("You do not have permission to alter membership status.")

    membership.is_active = not membership.is_active
    membership.save()
    status_label = "activated" if membership.is_active else "deactivated"
    messages.info(request, f'Membership for {membership.user.username} has been {status_label}.')
    return redirect('organizations:membership_list', pk=organization.pk)
