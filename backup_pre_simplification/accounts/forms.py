"""
Forms for Accounts & Authentication in EventGrid.
Provides beginner-friendly, secure forms for Registration, Login, and Profile updates.
"""
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import UserProfile


class UserRegistrationForm(forms.Form):
    """
    Form for registering a new user with username, full name, email, and password confirmation.
    Validates duplicate usernames and emails, enforces password confirmation, and hashes passwords.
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
        help_text='Must be at least 8 characters long and not easily guessable.'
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
        """
        Validate that the chosen username is unique (case-insensitive check).
        """
        username = self.cleaned_data.get('username', '').strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('A user with that username already exists. Please choose another.')
        return username

    def clean_email(self):
        """
        Validate that the chosen email is unique (case-insensitive check).
        """
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists. Please log in or use another email.')
        return email

    def clean(self):
        """
        Validate password match and test password against Django's configured password validators.
        """
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password:
            if password != confirm_password:
                self.add_error('confirm_password', 'Passwords do not match. Please re-enter.')
            else:
                # Use Django's built-in password validator rules
                try:
                    validate_password(password)
                except ValidationError as e:
                    self.add_error('password', e)

        return cleaned_data

    def save(self):
        """
        Create and persist the User and linked UserProfile.
        """
        username = self.cleaned_data['username']
        email = self.cleaned_data['email']
        password = self.cleaned_data['password']
        full_name = self.cleaned_data['full_name']

        # Create user with properly hashed password
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        # Update the automatically created profile with full_name
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.full_name = full_name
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
        """
        Authenticate credentials against either username or email.
        """
        cleaned_data = super().clean()
        identifier = cleaned_data.get('login_identifier', '').strip()
        password = cleaned_data.get('password')

        if identifier and password:
            # Check if identifier is an email address
            candidate_user = None
            if '@' in identifier:
                candidate_user = User.objects.filter(email__iexact=identifier).first()
            else:
                candidate_user = User.objects.filter(username__iexact=identifier).first()

            if candidate_user:
                # Authenticate using the canonical username
                self.user_cache = authenticate(
                    self.request,
                    username=candidate_user.username,
                    password=password
                )
            else:
                # Attempt direct username authentication just in case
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
        """
        Return the authenticated user instance.
        """
        return self.user_cache


class UserProfileEditForm(forms.Form):
    """
    Form allowing users to update their profile information (name, email, phone number, picture).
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
        # Prepopulate initial data from user and profile
        initial = kwargs.get('initial', {})
        initial.setdefault('full_name', self.profile.full_name)
        initial.setdefault('email', self.user.email)
        initial.setdefault('phone_number', self.profile.phone_number)
        kwargs['initial'] = initial
        super().__init__(*args, **kwargs)

    def clean_email(self):
        """
        Validate that the updated email is unique across other accounts.
        """
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError('This email is already in use by another account.')
        return email

    def clean_profile_picture(self):
        """
        Validate uploaded profile picture size (limit to 5MB) and file extension.
        """
        picture = self.cleaned_data.get('profile_picture')
        if picture and hasattr(picture, 'size'):
            # 5MB limit
            if picture.size > 5 * 1024 * 1024:
                raise ValidationError('Profile picture file size cannot exceed 5MB.')
            # Check extension
            name = picture.name.lower()
            allowed = ('.jpg', '.jpeg', '.png', '.webp', '.gif')
            if not any(name.endswith(ext) for ext in allowed):
                raise ValidationError('Invalid file type. Allowed formats: JPG, JPEG, PNG, WEBP, GIF.')
        return picture

    def save(self):
        """
        Save changes to both the User and UserProfile models.
        """
        email = self.cleaned_data['email']
        full_name = self.cleaned_data.get('full_name', '')
        phone_number = self.cleaned_data.get('phone_number', '')
        profile_picture = self.cleaned_data.get('profile_picture')

        # Update User email
        self.user.email = email
        self.user.save()

        # Update UserProfile fields
        self.profile.full_name = full_name
        self.profile.phone_number = phone_number
        if profile_picture:
            self.profile.profile_picture = profile_picture
        self.profile.save()

        return self.user, self.profile
