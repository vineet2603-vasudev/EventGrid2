"""
Forms for the Organization Management Module in EventGrid.
Provides beginner-friendly ModelForms for Organizations, Departments, SubDepartments, Clubs, and Memberships.
"""
from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from .models import Organization, Department, SubDepartment, Club, Membership


class OrganizationForm(forms.ModelForm):
    """
    Form for creating and editing an Organization.
    """
    class Meta:
        model = Organization
        fields = ['name', 'organization_type', 'contact_email', 'address', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Apex Engineering College'}),
            'organization_type': forms.Select(attrs={'class': 'form-select'}),
            'contact_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'contact@organization.edu'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Campus or office location'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'About this organization'}),
        }


class DepartmentForm(forms.ModelForm):
    """
    Form for creating and editing a Department within an Organization.
    """
    class Meta:
        model = Department
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Computer Science & Engineering'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Department overview'}),
        }

    def __init__(self, organization=None, *args, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if self.organization:
            qs = Department.objects.filter(organization=self.organization, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError('A department with this name already exists in this organization.')
        return name


class SubDepartmentForm(forms.ModelForm):
    """
    Form for creating and editing a SubDepartment within a Department.
    """
    class Meta:
        model = SubDepartment
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. AI & Machine Learning Lab'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Sub-department details'}),
        }

    def __init__(self, department=None, *args, **kwargs):
        self.department = department
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if self.department:
            qs = SubDepartment.objects.filter(department=self.department, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError('A sub-department with this name already exists in this department.')
        return name


class ClubForm(forms.ModelForm):
    """
    Form for creating and editing Clubs (Departmental or Central) within an Organization.
    """
    class Meta:
        model = Club
        fields = ['name', 'club_type', 'department', 'sub_department', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Student Activity Center (SAC) or Robotics Club'}),
            'club_type': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'sub_department': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Club goals and volunteer mission'}),
        }

    def __init__(self, organization=None, *args, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)
        if self.organization:
            self.fields['department'].queryset = self.organization.departments.all()
            self.fields['sub_department'].queryset = SubDepartment.objects.filter(department__organization=self.organization)
            self.fields['department'].empty_label = 'None (Central Club / Cross-departmental)'
            self.fields['sub_department'].empty_label = 'None'

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if self.organization:
            qs = Club.objects.filter(organization=self.organization, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError('A club with this name already exists in this organization.')
        return name


class MembershipForm(forms.ModelForm):
    """
    Form for adding a member to an Organization or Club and assigning their role.
    """
    user = forms.ModelChoiceField(
        queryset=User.objects.all().order_by('username'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text='Select an existing registered user to assign a role.'
    )

    class Meta:
        model = Membership
        fields = ['user', 'role', 'department', 'club', 'is_active']
        widgets = {
            'role': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'club': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, organization=None, *args, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)
        if self.organization:
            self.fields['department'].queryset = self.organization.departments.all()
            self.fields['club'].queryset = self.organization.clubs.all()
            self.fields['department'].empty_label = 'None (General Organization Level)'
            self.fields['club'].empty_label = 'None (Organization-wide Membership)'


class MembershipEditForm(forms.ModelForm):
    """
    Form for updating an existing member's role, association, or active status.
    """
    class Meta:
        model = Membership
        fields = ['role', 'department', 'club', 'is_active']
        widgets = {
            'role': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'club': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, organization=None, *args, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)
        if self.organization:
            self.fields['department'].queryset = self.organization.departments.all()
            self.fields['club'].queryset = self.organization.clubs.all()
            self.fields['department'].empty_label = 'None (General Organization Level)'
            self.fields['club'].empty_label = 'None (Organization-wide Membership)'
