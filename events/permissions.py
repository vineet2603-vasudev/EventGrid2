"""
Permission helpers for the Event Management Module in EventGrid.
"""
from accounts.permissions import can_manage_event, is_admin_user, is_manager_user


def can_view_event(user, event):
    """
    Determine if a user can view an event:
    - Managers/Admins with management access can always view.
    - Draft events are only visible to organizers/admins.
    - Cancelled and Published events are visible to all.
    """
    if can_manage_event(user, event):
        return True
    if event.status == 'DRAFT':
        return False
    return True
