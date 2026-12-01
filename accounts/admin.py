"""
Admin configuration for the Accounts module.
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import UserProfile


class UserProfileInline(admin.StackedInline):
    """
    Inline admin descriptor for UserProfile to edit profile fields directly in the User admin.
    """
    model = UserProfile
    can_delete = False
    verbose_name = 'Profile'
    verbose_name_plural = 'Profile'


class UserAdmin(BaseUserAdmin):
    """
    Customized User admin with UserProfile inline.
    """
    inlines = (UserProfileInline,)


# Re-register UserAdmin with the inline profile
admin.site.unregister(User)
admin.site.register(User, UserAdmin)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    """
    Direct ModelAdmin for UserProfile.
    """
    list_display = ('user', 'full_name', 'phone_number', 'created_at', 'updated_at')
    search_fields = ('user__username', 'user__email', 'full_name', 'phone_number')
    list_filter = ('created_at',)
    readonly_fields = ('created_at', 'updated_at')
