"""
Context processor to make unread notification count universally available across all templates.
"""
from .models import Notification


def unread_notifications(request):
    """
    Returns unread notification count for the currently authenticated user.
    """
    if request.user.is_authenticated:
        count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return {'unread_notifications_count': count}
    return {'unread_notifications_count': 0}
