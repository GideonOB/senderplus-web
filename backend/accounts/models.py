from datetime import timedelta
import random
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from .phones import validate_account_phone


class CustomerProfile(models.Model):
    GENDER_MALE = "male"
    GENDER_FEMALE = "female"
    GENDER_CHOICES = [
        (GENDER_MALE, "Male"),
        (GENDER_FEMALE, "Female"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    phone_number = models.CharField(max_length=20, validators=[validate_account_phone])
    street = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=120, blank=True, default="")
    region = models.CharField(max_length=120, blank=True, default="")
    ghana_post_gps = models.CharField(max_length=40, blank=True, default="")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True, default="")
    profile_picture = models.CharField(max_length=100, blank=True, null=True, editable=False)
    private_photo = models.OneToOneField(
        "packages.PrivateMedia", on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name="avatar",
    )
    address = models.CharField(max_length=255, blank=True)
    email_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.email} profile"


class EmailVerificationCode(models.Model):
    PURPOSE_SIGNUP = "signup"
    PURPOSE_SIGNIN_DEVICE = "signin_device"
    PURPOSE_PASSWORD_CHANGE = "password_change"

    PURPOSE_CHOICES = [
        (PURPOSE_SIGNUP, "Signup"),
        (PURPOSE_SIGNIN_DEVICE, "Signin Device"),
        (PURPOSE_PASSWORD_CHANGE, "Password Change"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_codes"
    )
    code = models.CharField(max_length=6)
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES, default=PURPOSE_SIGNUP)
    challenge_token = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)

    @staticmethod
    def generate_code() -> str:
        return f"{random.randint(0, 999999):06d}"

    @staticmethod
    def generate_challenge_token() -> str:
        return uuid.uuid4().hex

    @classmethod
    def create_for_user(
        cls,
        user,
        ttl_minutes: int = 10,
        purpose: str = PURPOSE_SIGNUP,
        challenge_token: str = "",
    ):
        return cls.objects.create(
            user=user,
            code=cls.generate_code(),
            purpose=purpose,
            challenge_token=challenge_token,
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )

    def is_valid(self) -> bool:
        return (not self.used) and self.expires_at >= timezone.now()

    def mark_used(self):
        self.used = True
        self.save(update_fields=["used"])


class TrustedDevice(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="trusted_devices",
    )
    device_id = models.CharField(max_length=128)
    last_used_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "device_id")

    def __str__(self):
        return f"{self.user.email} - {self.device_id}"


class SupabaseIdentity(models.Model):
    """An explicit identity link, never inferred from a matching email address."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               related_name="supabase_identity")
    subject = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.subject)


class UserRole(models.Model):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        DRIVER = "driver", "Driver"
        DISPATCHER = "dispatcher", "Dispatcher"
        MANAGER = "manager", "Manager"
        ADMIN = "admin", "Admin"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="senderplus_roles")
    role = models.CharField(max_length=20, choices=Role.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="unique_user_role")]

    def __str__(self):
        return f"{self.user_id}: {self.role}"
