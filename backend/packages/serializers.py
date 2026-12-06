from decimal import Decimal

from django.conf import settings
from rest_framework import serializers

from accounts.phones import normalize_ghana_phone
from accounts.serializers import GHANA_REGIONS

from .models import Package
from .private_media import photo_state


BOOKING_FIELDS = [
    "service", "booking_role", "pickup_area", "delivery_area", "campus", "hall",
    "transport_operator", "parcel_reference", "expected_arrival", "pickup_gps",
    "delivery_gps", "pickup_region", "delivery_region", "pickup_instructions", "delivery_instructions", "weight_known",
    "packed_size", "parcel_count", "dimensions", "handling",
]


class PackageCreateSerializer(serializers.ModelSerializer):
    photo = serializers.FileField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = Package
        fields = [
            "sender_name",
            "sender_phone",
            "sender_email",
            "sender_address",
            "recipient_name",
            "recipient_phone",
            "recipient_email",
            "recipient_address",
            "package_name",
            "package_type",
            "weight",
            "value",
            "description",
            "photo",
        ]

    weight = serializers.DecimalField(max_digits=10, decimal_places=2)

    # Make email optional like in your FastAPI code
    sender_email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    recipient_email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    value = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    description = serializers.CharField(required=False, allow_blank=True)


class BookingCreateSerializer(PackageCreateSerializer):
    service = serializers.ChoiceField(choices=Package.Service.choices)
    booking_role = serializers.ChoiceField(choices=Package.BookingRole.choices)
    pickup_region = serializers.ChoiceField(choices=GHANA_REGIONS, required=False, allow_blank=True)
    delivery_region = serializers.ChoiceField(choices=GHANA_REGIONS, required=False, allow_blank=True)
    weight_known = serializers.ChoiceField(choices=["true", "false"])
    weight = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
                                      allow_null=True, required=False)
    value = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    parcel_count = serializers.IntegerField(min_value=1, max_value=2147483647)
    package_type = serializers.ChoiceField(choices=["documents", "clothing", "food", "electronics", "luggage", "other"])
    packed_size = serializers.ChoiceField(choices=["envelope", "small", "medium", "large", "bulky", "unsure"])
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    class Meta(PackageCreateSerializer.Meta):
        fields = PackageCreateSerializer.Meta.fields + BOOKING_FIELDS

    def validate_sender_phone(self, value):
        return normalize_ghana_phone(value)

    def validate_recipient_phone(self, value):
        return normalize_ghana_phone(value)

    def validate(self, attrs):
        errors = {}
        known = attrs["weight_known"] == "true"
        if known != (attrs.get("weight") is not None):
            errors["weight"] = "Enter a positive weight or leave it empty for unknown weight."
        if attrs["package_type"] == "other" and not attrs.get("description"):
            errors["description"] = "Describe the parcel contents."
        campus = attrs["service"] == Package.Service.CAMPUS
        if campus and not attrs.get("campus"):
            errors["campus"] = "Enter a campus."
        if not campus:
            for field in ("campus", "hall", "transport_operator", "parcel_reference", "expected_arrival"):
                if attrs.get(field):
                    errors[field] = "This field is only used for bus-station-to-campus bookings."
        for field in ("pickup_area", "delivery_area"):
            area = attrs.get(field)
            if not area:
                errors[field] = "Enter the town or service area."
            elif settings.BOOKING_SUPPORTED_AREAS and area.casefold() not in settings.BOOKING_SUPPORTED_AREAS:
                errors[field] = "This area is outside the configured service areas."
        if errors:
            raise serializers.ValidationError(errors)
        attrs.update(
            weight_known=known,
            weight=attrs.get("weight"),
            clarification_required=not known or attrs["packed_size"] in ("bulky", "unsure"),
            status="waiting_bus" if campus else "awaiting_pickup",
        )
        return attrs


class PublicTrackingSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Package
        fields = ["tracking_id", "status", "status_display", "created_at", "updated_at"]


class PackageSummarySerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Package
        fields = [
            "tracking_id",
            "package_name",
            "service",
            "status",
            "status_display",
            "created_at",
            "updated_at",
        ]


class PackageDetailSerializer(serializers.ModelSerializer):
    status_display = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    photo = serializers.SerializerMethodField()
    photo_state = serializers.SerializerMethodField()
    booking_email_state = serializers.SerializerMethodField()

    class Meta:
        model = Package
        fields = [
            "tracking_id",
            "sender_name",
            "sender_phone",
            "sender_email",
            "sender_address",
            "recipient_name",
            "recipient_phone",
            "recipient_email",
            "recipient_address",
            "package_name",
            "package_type",
            "weight",
            "value",
            "description",
            "photo",
            "photo_url",
            "photo_state",
            "booking_email_state",
            "status",
            "status_display",
            "created_at",
            "updated_at",
        ] + BOOKING_FIELDS

    def get_status_display(self, obj):
        return obj.get_status_display()

    def get_photo_url(self, obj):
        return None

    def get_photo(self, obj):
        return None

    def get_photo_state(self, obj):
        return photo_state(obj, "photo")

    def get_booking_email_state(self, obj):
        notification = getattr(obj, "confirmation_email", None)
        return notification.state if notification else None
