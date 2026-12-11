import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

STATUS_CHOICES = [
    ("waiting_bus", "Waiting for package to reach bus station"),
    ("en_route_campus", "Package in our van en route to campus"),
    ("at_campus_hub", "Package at our campus hub"),
    ("awaiting_pickup", "Awaiting pickup"),
    ("out_for_delivery", "Out for doorstep delivery"),
    ("doorstep_delivered", "Delivered to recipient"),
    ("delivered", "Package delivered to recipient"),
    ("booking_received", "Booking received"),
    ("general_awaiting_pickup", "Awaiting pickup"),
    ("in_transit", "Collected and in transit"),
    ("general_out_for_delivery", "Out for delivery"),
    ("general_delivered", "Delivered"),
]

STATUS_ORDER = [
    "waiting_bus",
    "en_route_campus",
    "at_campus_hub",
    "delivered",
]


DOORSTEP_STATUS_ORDER = ["awaiting_pickup", "out_for_delivery", "doorstep_delivered"]
GENERAL_STATUS_ORDER = [
    "booking_received", "general_awaiting_pickup", "in_transit", "general_out_for_delivery", "general_delivered",
]


class BusinessProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    town = models.CharField(max_length=120, blank=True)
    removed = models.BooleanField(default=False, editable=False)
    request_key = models.UUIDField(null=True, editable=False)
    request_digest = models.CharField(max_length=64, blank=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "request_key"], name="unique_business_request"),
        ]

    def __str__(self):
        return self.name or "Removed business"


class Package(models.Model):
    class Service(models.TextChoices):
        CAMPUS = "bus_to_campus", "Bus station to campus"
        DOORSTEP = "doorstep", "Doorstep delivery"
        GENERAL = "general", "General delivery"

    class Purpose(models.TextChoices):
        PERSONAL = "personal", "Personal delivery"
        BUSINESS = "business", "Business delivery"

    class BusinessParty(models.TextChoices):
        SENDER = "sender", "Sender"
        RECIPIENT = "recipient", "Recipient"
        BOTH = "both", "Both"

    class BookingRole(models.TextChoices):
        SENDER = "sender", "Sender"
        RECIPIENT = "recipient", "Recipient"
        THIRD_PARTY = "third_party", "Booking for someone else"

    service = models.CharField(max_length=20, choices=Service.choices, default=Service.CAMPUS)
    booking_role = models.CharField(max_length=20, choices=BookingRole.choices, blank=True, default="")
    purpose = models.CharField(max_length=10, choices=Purpose.choices, null=True, blank=True)
    business_party = models.CharField(max_length=10, choices=BusinessParty.choices, null=True, blank=True)
    sender_business_name = models.CharField(max_length=255, null=True, blank=True)
    recipient_business_name = models.CharField(max_length=255, null=True, blank=True)
    sender_business_profile = models.ForeignKey(BusinessProfile, null=True, blank=True, on_delete=models.SET_NULL,
                                              related_name="sender_bookings")
    recipient_business_profile = models.ForeignKey(BusinessProfile, null=True, blank=True, on_delete=models.SET_NULL,
                                                 related_name="recipient_bookings")
    pickup_area = models.CharField(max_length=120, blank=True, default="")
    delivery_area = models.CharField(max_length=120, blank=True, default="")
    pickup_region = models.CharField(max_length=120, blank=True, default="")
    delivery_region = models.CharField(max_length=120, blank=True, default="")
    campus = models.CharField(max_length=255, blank=True, default="")
    hall = models.CharField(max_length=255, blank=True, default="")
    transport_operator = models.CharField(max_length=255, blank=True, default="")
    parcel_reference = models.CharField(max_length=255, blank=True, default="")
    expected_arrival = models.CharField(max_length=255, blank=True, default="")
    pickup_gps = models.CharField(max_length=40, blank=True, default="")
    delivery_gps = models.CharField(max_length=40, blank=True, default="")
    pickup_instructions = models.CharField(max_length=500, blank=True, default="")
    delivery_instructions = models.CharField(max_length=500, blank=True, default="")
    weight_known = models.BooleanField(null=True, default=None)
    packed_size = models.CharField(max_length=30, blank=True, default="")
    parcel_count = models.PositiveIntegerField(null=True, blank=True)
    dimensions = models.CharField(max_length=255, blank=True, default="")
    handling = models.CharField(max_length=500, blank=True, default="")
    clarification_required = models.BooleanField(default=False)
    clarification_notes = models.TextField(blank=True, default="")
    idempotency_key = models.UUIDField(null=True, editable=False)
    request_fingerprint = models.CharField(max_length=64, blank=True, default="", editable=False)

    class Meta:
        permissions = [("advance_package_status", "Can advance delivery status")]
        indexes = [models.Index(fields=["booked_by", "-created_at", "-id"], name="booking_owner_recent_idx")]
        constraints = [
            models.UniqueConstraint(fields=["booked_by", "idempotency_key"], name="unique_package_booking_request"),
        ]

    tracking_id = models.CharField(
        max_length=32, unique=True, editable=False, db_index=True
    )
    # The booking account does not establish legal ownership of the parcel.
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="booked_packages",
    )

    # Sender
    sender_name = models.CharField(max_length=255)
    sender_phone = models.CharField(max_length=50)
    sender_email = models.EmailField(blank=True, null=True)
    sender_address = models.CharField(max_length=255)

    # Recipient
    recipient_name = models.CharField(max_length=255)
    recipient_phone = models.CharField(max_length=50)
    recipient_email = models.EmailField(blank=True, null=True)
    recipient_address = models.CharField(max_length=255)

    # Package
    package_name = models.CharField(max_length=255)
    package_type = models.CharField(max_length=255)
    weight = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    value = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    description = models.TextField(blank=True, null=True)

    # Historical filename retained for unavailable-photo reporting, never opened.
    photo = models.CharField(max_length=100, blank=True, null=True, editable=False)
    private_photo = models.OneToOneField(
        "PrivateMedia", on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name="parcel",
    )

    status = models.CharField(
        max_length=50,
        choices=STATUS_CHOICES,
        default="waiting_bus",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.tracking_id:
            self.tracking_id = uuid.uuid4().hex
        super().save(*args, **kwargs)

    @transaction.atomic
    def advance_status(self):
        current = type(self).objects.select_for_update().get(pk=self.pk)
        if current.assignments.exists():
            return False
        self.status = current.status
        order = {
            self.Service.CAMPUS: STATUS_ORDER,
            self.Service.DOORSTEP: DOORSTEP_STATUS_ORDER,
            self.Service.GENERAL: GENERAL_STATUS_ORDER,
        }.get(current.service, ())
        if current.status not in order[:-1]:
            return False
        self.status = order[order.index(current.status) + 1]
        self.save(update_fields=["status", "updated_at"])
        return True


TERMINAL_STATUSES = ("delivered", "doorstep_delivered", "general_delivered")


class SavedAddress(models.Model):
    class BookingSide(models.TextChoices):
        PICKUP = "pickup", "Pickup"
        DELIVERY = "delivery", "Delivery"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    label = models.CharField(max_length=80)
    contact_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=20)
    address = models.CharField(max_length=255)
    town = models.CharField(max_length=120)
    region = models.CharField(max_length=120, blank=True)
    ghana_post_gps = models.CharField(max_length=40, blank=True)
    campus = models.CharField(max_length=255, blank=True)
    hall = models.CharField(max_length=255, blank=True)
    instructions = models.CharField(max_length=500, blank=True)
    is_default = models.BooleanField(default=False)
    removed = models.BooleanField(default=False, editable=False)
    booking = models.ForeignKey(Package, on_delete=models.SET_NULL, null=True, editable=False)
    booking_side = models.CharField(max_length=10, choices=BookingSide.choices, blank=True)
    request_key = models.UUIDField(editable=False)
    request_digest = models.CharField(max_length=64, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "request_key"], name="unique_address_request"),
            models.UniqueConstraint(fields=["owner", "booking", "booking_side"], name="unique_address_booking_side"),
            models.UniqueConstraint(fields=["owner"], condition=models.Q(is_default=True), name="unique_default_saved_address"),
        ]


class SupportRequest(models.Model):
    class Category(models.TextChoices):
        DELIVERY = "delivery", "Delivery question"
        CHANGE = "address_change", "Address change request for review"
        CANCEL = "cancellation", "Cancellation request for review"
        ACCOUNT = "account", "Account help"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEW = "in_review", "In review"
        RESOLVED = "resolved", "Resolved"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    booking = models.ForeignKey(Package, on_delete=models.SET_NULL, null=True, blank=True)
    subject = models.CharField(max_length=160)
    category = models.CharField(max_length=20, choices=Category.choices)
    message = models.TextField(max_length=4000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    request_key = models.UUIDField(editable=False)
    request_digest = models.CharField(max_length=64, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "request_key"], name="unique_support_request_key"),
        ]
        indexes = [models.Index(fields=["owner", "-updated_at", "-id"], name="support_owner_recent_idx")]


class SupportMessage(models.Model):
    ticket = models.ForeignKey(SupportRequest, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    from_staff = models.BooleanField(default=False, editable=False)
    message = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)
    request_key = models.UUIDField(null=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["ticket", "request_key"], name="unique_support_message_key"),
        ]


class SupportInternalNote(models.Model):
    ticket = models.ForeignKey(SupportRequest, on_delete=models.CASCADE, related_name="internal_notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    message = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)


class PrivateMedia(models.Model):
    class Purpose(models.TextChoices):
        PARCEL = "parcel", "Parcel photo"
        PROOF = "proof", "Delivery proof"
        PROFILE = "profile", "Profile photo"

    class State(models.TextChoices):
        PENDING = "pending", "Pending attachment"
        ATTACHED = "attached", "Attached"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    bucket = models.CharField(max_length=63)
    path = models.CharField(max_length=100)
    content_type = models.CharField(max_length=40)
    byte_size = models.PositiveIntegerField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bucket", "path"], name="unique_private_storage_object"),
        ]
        indexes = [models.Index(fields=["updated_at"], name="private_media_age_idx")]


class BookingEmail(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        ACCEPTED = "accepted", "Accepted by SMTP"
        FAILED = "failed", "Failed"
        UNCERTAIN = "uncertain", "Provider outcome uncertain"

    booking = models.OneToOneField(Package, on_delete=models.CASCADE, related_name="confirmation_email")
    recipient = models.EmailField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    lease = models.UUIDField(null=True)
    lease_expires_at = models.DateTimeField(null=True)
    last_error = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["state", "next_attempt_at", "id"], name="booking_email_due_idx")]
