"""
Forms for Accounts & Authentication in EventGrid.
Provides beginner-friendly, secure forms for Registration, Login, Profile updates,
and Admin management of Managers, Volunteers, and Students.
"""
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import UserProfile, VolunteerProfile


class UserRegistrationForm(forms.Form):
    """
    Form for registering a new user as a Student.
    """
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your username',
            'autocomplete': 'username',
        }),
        help_text='Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only.'
    )
    full_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your full name',
            'autocomplete': 'name',
        }),
        help_text='Your full display name.'
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'name@example.com',
            'autocomplete': 'email',
        }),
        help_text='A valid email address for account notifications.'
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Create a secure password',
            'autocomplete': 'new-password',
        }),
        help_text='Must be at least 8 characters long.'
    )
    confirm_password = forms.CharField(
        required=True,
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm your password',
            'autocomplete': 'new-password',
        }),
        help_text='Enter the same password again to verify.'
    )

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('A user with that username already exists. Please choose another.')
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists. Please log in or use another email.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password:
            if password != confirm_password:
                self.add_error('confirm_password', 'Passwords do not match. Please re-enter.')
            else:
                try:
                    validate_password(password)
                except ValidationError as e:
                    self.add_error('password', e)

        return cleaned_data

    def save(self):
        username = self.cleaned_data['username']
        email = self.cleaned_data['email']
        password = self.cleaned_data['password']
        full_name = self.cleaned_data['full_name']

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.full_name = full_name
        profile.role = 'STUDENT'
        profile.save()

        return user


class UserLoginForm(forms.Form):
    """
    Form allowing users to authenticate via either username or email address.
    """
    login_identifier = forms.CharField(
        label='Username or Email',
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your username or email address',
            'autocomplete': 'username',
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        })
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get('login_identifier', '').strip()
        password = cleaned_data.get('password')

        if identifier and password:
            candidate_user = None
            if '@' in identifier:
                candidate_user = User.objects.filter(email__iexact=identifier).first()
            else:
                candidate_user = User.objects.filter(username__iexact=identifier).first()

            if candidate_user:
                self.user_cache = authenticate(
                    self.request,
                    username=candidate_user.username,
                    password=password
                )
            else:
                self.user_cache = authenticate(
                    self.request,
                    username=identifier,
                    password=password
                )

            if self.user_cache is None:
                raise ValidationError('Invalid username/email or password. Please try again.')
            elif not self.user_cache.is_active:
                raise ValidationError('This user account is currently inactive.')

        return cleaned_data

    def get_user(self):
        return self.user_cache


class UserProfileEditForm(forms.Form):
    """
    Form allowing users to update their profile information and skills (if volunteer).
    """
    full_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Your full name',
        })
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'name@example.com',
        })
    )
    phone_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. +1 555-123-4567',
        })
    )
    skills = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'e.g. Crowd Management, AV Tech, First Aid, Hospitality',
        }),
        help_text='Your operational skills and capabilities (for volunteers).'
    )
    profile_picture = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-control',
        }),
        help_text='Allowed formats: JPG, JPEG, PNG, WEBP, GIF (Max 5MB).'
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        self.profile, _ = UserProfile.objects.get_or_create(user=user)
        self.volunteer_profile = getattr(user, 'volunteer_profile', None)

        initial = kwargs.get('initial', {})
        initial.setdefault('full_name', self.profile.full_name)
        initial.setdefault('email', self.user.email)
        initial.setdefault('phone_number', self.profile.phone_number)
        if self.volunteer_profile:
            initial.setdefault('skills', self.volunteer_profile.skills)
        kwargs['initial'] = initial
        super().__init__(*args, **kwargs)

        # Hide skills field if user is not a volunteer
        if self.profile.role != 'VOLUNTEER':
            self.fields['skills'].widget = forms.HiddenInput()
            self.fields['skills'].required = False

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError('This email is already in use by another account.')
        return email

    def save(self):
        email = self.cleaned_data['email']
        full_name = self.cleaned_data.get('full_name', '')
        phone_number = self.cleaned_data.get('phone_number', '')
        profile_picture = self.cleaned_data.get('profile_picture')
        skills = self.cleaned_data.get('skills', '')

        self.user.email = email
        self.user.save()

        self.profile.full_name = full_name
        self.profile.phone_number = phone_number
        if profile_picture:
            self.profile.profile_picture = profile_picture
        self.profile.save()

        if self.profile.role == 'VOLUNTEER':
            vp, _ = VolunteerProfile.objects.get_or_create(user=self.user)
            vp.skills = skills
            vp.save()

        return self.user, self.profile


class AdminUserCreateForm(forms.Form):
    """
    Form for Admins to create new users (Manager, Volunteer, or Student).
    """
    ROLE_CHOICES = [
        ('MANAGER', 'Manager'),
        ('VOLUNTEER', 'Volunteer'),
        ('STUDENT', 'User/Student'),
        ('ADMIN', 'Admin'),
    ]

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'})
    )
    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Full Name'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email address'})
    )
    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Initial Password'})
    )
    skills = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Skills (for volunteers)'})
    )

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('Username already exists.')
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('Email already registered.')
        return email

    def save(self):
        username = self.cleaned_data['username']
        email = self.cleaned_data['email']
        password = self.cleaned_data['password']
        full_name = self.cleaned_data['full_name']
        role = self.cleaned_data['role']
        skills = self.cleaned_data.get('skills', '')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )
        if role == 'ADMIN':
            user.is_staff = True
            user.is_superuser = True
            user.save()

        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.full_name = full_name
        profile.role = role
        profile.save()

        if role == 'VOLUNTEER':
            vp, _ = VolunteerProfile.objects.get_or_create(user=user)
            vp.skills = skills
            vp.save()

        return user


class AdminUserEditForm(forms.Form):
    """
    Form for Admins to update user details, change roles, or toggle active status.
    """
    ROLE_CHOICES = [
        ('ADMIN', 'Admin'),
        ('MANAGER', 'Manager'),
        ('VOLUNTEER', 'Volunteer'),
        ('STUDENT', 'User/Student'),
    ]

    full_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    phone_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    skills = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        help_text='Operational skills (for volunteers).'
    )
    is_active = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )

    def __init__(self, target_user, *args, **kwargs):
        self.target_user = target_user
        self.profile, _ = UserProfile.objects.get_or_create(user=target_user)
        self.volunteer_profile = getattr(target_user, 'volunteer_profile', None)

        initial = kwargs.get('initial', {})
        initial.setdefault('full_name', self.profile.full_name)
        initial.setdefault('email', target_user.email)
        initial.setdefault('role', self.profile.role)
        initial.setdefault('phone_number', self.profile.phone_number)
        initial.setdefault('is_active', target_user.is_active)
        if self.volunteer_profile:
            initial.setdefault('skills', self.volunteer_profile.skills)
        kwargs['initial'] = initial
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.target_user.pk).exists():
            raise ValidationError('Email already in use by another user.')
        return email

    def save(self):
        self.target_user.email = self.cleaned_data['email']
        self.target_user.is_active = self.cleaned_data['is_active']
        role = self.cleaned_data['role']

        if role == 'ADMIN':
            self.target_user.is_staff = True
            self.target_user.is_superuser = True
        else:
            self.target_user.is_staff = False
            self.target_user.is_superuser = False
        self.target_user.save()

        self.profile.full_name = self.cleaned_data.get('full_name', '')
        self.profile.phone_number = self.cleaned_data.get('phone_number', '')
        self.profile.role = role
        self.profile.save()

        if role == 'VOLUNTEER':
            vp, _ = VolunteerProfile.objects.get_or_create(user=self.target_user)
            vp.skills = self.cleaned_data.get('skills', '')
            vp.save()

        return self.target_user
