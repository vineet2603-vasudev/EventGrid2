"""
Django Admin registration for the Organizations module.
"""
from django.contrib import admin
from .models import Organization, Department, SubDepartment, Club, Membership


class DepartmentInline(admin.TabularInline):
    model = Department
    extra = 1


class ClubInline(admin.TabularInline):
    model = Club
    extra = 1


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 1
    autocomplete_fields = ['user']


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization_type', 'contact_email', 'created_at', 'updated_at')
    search_fields = ('name', 'contact_email', 'address')
    list_filter = ('organization_type', 'created_at')
    inlines = [DepartmentInline, ClubInline, MembershipInline]


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'created_at')
    search_fields = ('name', 'organization__name')
    list_filter = ('organization',)


@admin.register(SubDepartment)
class SubDepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'department', 'get_organization', 'created_at')
    search_fields = ('name', 'department__name', 'department__organization__name')
    list_filter = ('department__organization',)

    @admin.display(description='Organization')
    def get_organization(self, obj):
        return obj.department.organization.name


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'club_type', 'department', 'sub_department', 'created_at')
    search_fields = ('name', 'organization__name', 'department__name')
    list_filter = ('club_type', 'organization')


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'organization', 'role', 'club', 'department', 'is_active', 'joined_at')
    search_fields = ('user__username', 'user__email', 'organization__name', 'club__name')
    list_filter = ('role', 'is_active', 'organization')
