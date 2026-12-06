from uuid import uuid4

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers

from .models import CustomerProfile, EmailVerificationCode, UserRole
from .phones import normalize_account_phone

User = get_user_model()

GHANA_REGIONS = [
    "Ahafo",
    "Ashanti",
    "Bono",
    "Bono East",
    "Central",
    "Eastern",
    "Greater Accra",
    "North East",
    "Northern",
    "Oti",
    "Savannah",
    "Upper East",
    "Upper West",
    "Volta",
    "Western",
    "Western North",
]


class CustomerProfileSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    first_name = serializers.CharField(source="user.first_name", required=False, max_length=150)
    last_name = serializers.CharField(source="user.last_name", required=False, allow_blank=True, max_length=150)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    profile_picture = serializers.SerializerMethodField()
    profile_photo_state = serializers.SerializerMethodField()
    phone_number = serializers.CharField(required=False, max_length=40, allow_blank=True)

    class Meta:
        model = CustomerProfile
        fields = [
            "roles",
            "first_name",
            "last_name",
            "username",
            "email",
            "gender",
            "phone_number",
            "street",
            "city",
            "region",
            "ghana_post_gps",
            "address",
            "profile_picture",
            "profile_photo_state",
            "email_verified",
        ]
        read_only_fields = ["email_verified"]

    def get_profile_picture(self, instance):
        return None

    def get_profile_photo_state(self, instance):
        from packages.private_media import photo_state
        return photo_state(instance, "profile_picture")

    def get_roles(self, instance):
        return list(instance.user.senderplus_roles.order_by("role").values_list("role", flat=True))

    def validate_phone_number(self, value):
        if self.instance and value == self.instance.phone_number:
            return value
        return normalize_account_phone(value)

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        user = instance.user
        if "first_name" in user_data:
            user.first_name = user_data["first_name"]
        if "last_name" in user_data:
            user.last_name = user_data["last_name"]

        if validated_data:
            instance.save(update_fields=[*validated_data, "updated_at"])
        user.save(update_fields=["first_name", "last_name"])
        return instance


class SignupSerializer(serializers.Serializer):
    username = serializers.CharField(required=False, allow_blank=False, max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    gender = serializers.ChoiceField(choices=CustomerProfile.GENDER_CHOICES, required=False, allow_blank=True)
    phone_number = serializers.CharField(max_length=40)
    street = serializers.CharField(required=False, allow_blank=True, max_length=255)
    city = serializers.CharField(required=False, allow_blank=True, max_length=120)
    region = serializers.ChoiceField(choices=GHANA_REGIONS, required=False, allow_blank=True)
    ghana_post_gps = serializers.CharField(
        required=False, allow_blank=True, max_length=40
    )

    def validate_username(self, value):
        username = value.strip()
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError(
                "An account with this username already exists."
            )
        return username

    def validate_email(self, value):
        email = value.lower().strip()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )
        return email

    def validate_phone_number(self, value):
        return normalize_account_phone(value)

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data.get("username") or f"customer_{uuid4().hex}",
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=validated_data["first_name"],
            last_name=validated_data.get("last_name", ""),
        )
        CustomerProfile.objects.create(
            user=user,
            gender=validated_data.get("gender", ""),
            phone_number=validated_data["phone_number"],
            street=validated_data.get("street", ""),
            city=validated_data.get("city", ""),
            region=validated_data.get("region", ""),
            ghana_post_gps=validated_data.get("ghana_post_gps", ""),
            address=", ".join(validated_data[key] for key in ("street", "city", "region") if validated_data.get(key))[:255],
        )
        UserRole.objects.get_or_create(user=user, role=UserRole.Role.CUSTOMER)
        return user


class SigninSerializer(serializers.Serializer):
    username = serializers.CharField(required=False, allow_blank=True, max_length=150)
    email = serializers.EmailField(required=False)
    password = serializers.CharField(write_only=True)
    device_id = serializers.CharField(required=False, allow_blank=True, max_length=128)

    def validate(self, attrs):
        identifier = (attrs.get("username") or attrs.get("email") or "").strip()
        password = attrs.get("password")

        if not identifier:
            raise serializers.ValidationError("Username or email is required.")

        matched_user = (
            User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(username__iexact=identifier).first()
        )
        username = matched_user.get_username() if matched_user else identifier
        user = authenticate(username=username, password=password)
        if not user:
            raise serializers.ValidationError("Invalid email or password.")
        attrs["user"] = user
        attrs["device_id"] = (attrs.get("device_id") or "").strip()
        return attrs


class SendCodeSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    purpose = serializers.ChoiceField(
        choices=[
            EmailVerificationCode.PURPOSE_SIGNUP,
            EmailVerificationCode.PURPOSE_SIGNIN_DEVICE,
            EmailVerificationCode.PURPOSE_PASSWORD_CHANGE,
        ],
        required=False,
        default=EmailVerificationCode.PURPOSE_SIGNUP,
    )

    def validate(self, attrs):
        email = attrs.get("email", "").lower().strip()
        purpose = attrs.get("purpose", EmailVerificationCode.PURPOSE_SIGNUP)
        request = self.context.get("request")

        if purpose == EmailVerificationCode.PURPOSE_PASSWORD_CHANGE:
            if not request or not request.user or not request.user.is_authenticated:
                raise serializers.ValidationError(
                    "Authentication required for password change code."
                )
            attrs["user"] = request.user
            return attrs

        if not email:
            raise serializers.ValidationError(
                "Email is required for this verification flow."
            )

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise serializers.ValidationError("No account found for this email.")

        attrs["user"] = user
        attrs["email"] = email
        return attrs


class VerifyCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(min_length=6, max_length=6)
    purpose = serializers.ChoiceField(
        choices=[
            EmailVerificationCode.PURPOSE_SIGNUP,
            EmailVerificationCode.PURPOSE_SIGNIN_DEVICE,
            EmailVerificationCode.PURPOSE_PASSWORD_CHANGE,
        ],
        required=False,
        default=EmailVerificationCode.PURPOSE_SIGNUP,
    )
    challenge_token = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=64
    )
    device_id = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=128
    )

    def validate(self, attrs):
        email = attrs.get("email", "").lower()
        code = attrs.get("code")
        purpose = attrs.get("purpose", EmailVerificationCode.PURPOSE_SIGNUP)
        challenge_token = (attrs.get("challenge_token") or "").strip()

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise serializers.ValidationError("No account found for this email.")

        verification = (
            EmailVerificationCode.objects.filter(user=user, code=code, purpose=purpose)
            .order_by("-created_at")
            .first()
        )
        if not verification or not verification.is_valid():
            raise serializers.ValidationError("Invalid or expired verification code.")

        if purpose == EmailVerificationCode.PURPOSE_SIGNIN_DEVICE:
            if not challenge_token:
                raise serializers.ValidationError("Challenge token is required.")
            if verification.challenge_token != challenge_token:
                raise serializers.ValidationError("Invalid challenge token.")

        attrs["verification"] = verification
        attrs["user"] = user
        attrs["purpose"] = purpose
        attrs["device_id"] = (attrs.get("device_id") or "").strip()
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    code = serializers.CharField(write_only=True, min_length=6, max_length=6)

    def validate(self, attrs):
        request = self.context.get("request")
        user = request.user

        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError("Current password is incorrect.")

        validate_password(attrs["new_password"], user=user)

        verification = (
            EmailVerificationCode.objects.filter(
                user=user,
                code=attrs["code"],
                purpose=EmailVerificationCode.PURPOSE_PASSWORD_CHANGE,
            )
            .order_by("-created_at")
            .first()
        )
        if not verification or not verification.is_valid():
            raise serializers.ValidationError(
                "Invalid or expired password change code."
            )

        attrs["verification"] = verification
        return attrs
