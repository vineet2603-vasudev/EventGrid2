"""
Permission check utilities for the Organizations module.
Enforces role-based checks for Organization Admins and Managers.
"""
from .models import Membership


def is_org_admin(user, organization):
    """
    Check if the user is a superuser or holds an active 'ADMIN' role in the given organization.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return Membership.objects.filter(
        user=user,
        organization=organization,
        role='ADMIN',
        is_active=True
    ).exists()


def can_manage_org(user, organization):
    """
    Check if the user can manage the organization (Superuser, Admin, or Manager).
    Ordinary volunteers and team leads are restricted from structural modifications.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return Membership.objects.filter(
        user=user,
        organization=organization,
        role__in=['ADMIN', 'MANAGER'],
        is_active=True
    ).exists()
