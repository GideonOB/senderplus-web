from functools import cached_property
from math import cos, radians

from shapely.geometry import Polygon
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from packages.models import Package


class Driver(models.Model):
    class Kind(models.TextChoices):
        FLEET = "fleet", "Sender+ fleet"
        PARTNER = "partner", "Independent partner"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=Kind.choices)

    def __str__(self):
        return f"{self.user} ({self.get_kind_display()})"


class Vehicle(models.Model):
    label = models.CharField(max_length=80, unique=True)

    def __str__(self):
        return self.label


class Pairing(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["driver", "vehicle"], name="unique_driver_vehicle")]

    def __str__(self):
        return f"{self.driver} — {self.vehicle}"


class Decision(models.Model):
    class Outcome(models.TextChoices):
        APPROVED = "approved", "Approved"
        SUSPENDED = "suspended", "Suspended"
        DECLINED = "declined", "Declined"

    driver = models.ForeignKey(Driver, blank=True, null=True, on_delete=models.PROTECT)
    vehicle = models.ForeignKey(Vehicle, blank=True, null=True, on_delete=models.PROTECT)
    pairing = models.ForeignKey(Pairing, blank=True, null=True, on_delete=models.PROTECT)
    outcome = models.CharField(max_length=12, choices=Outcome.choices)
    reason = models.TextField()
    effective_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, editable=False, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(driver__isnull=False, vehicle__isnull=True, pairing__isnull=True) |
                models.Q(driver__isnull=True, vehicle__isnull=False, pairing__isnull=True) |
                models.Q(driver__isnull=True, vehicle__isnull=True, pairing__isnull=False)
            ), name="one_vetting_subject"),
            models.CheckConstraint(condition=models.Q(expires_at__isnull=True) |
                                   models.Q(expires_at__gt=models.F("effective_at")), name="valid_vetting_interval"),
        ]

    def clean(self):
        if sum(bool(pk) for pk in (self.driver_id, self.vehicle_id, self.pairing_id)) != 1:
            raise ValidationError("Select exactly one driver, vehicle or pairing.")
        if self.expires_at and self.effective_at and self.expires_at <= self.effective_at:
            raise ValidationError({"expires_at": "Expiry must follow the effective date."})

    def __str__(self):
        return f"{self.driver or self.vehicle or self.pairing} — {self.get_outcome_display()}"


class DirectTask(Package):
    """The booking itself identifies its single direct task."""
    class Meta:
        proxy = True
        verbose_name = "dispatch booking"
        default_permissions = ()


class Assignment(models.Model):
    task = models.ForeignKey(DirectTask, related_name="assignments", on_delete=models.PROTECT)
    pairing = models.ForeignKey(Pairing, on_delete=models.PROTECT)
    dispatcher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    request_id = models.UUIDField()
    assigned_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True)
    reason = models.CharField(max_length=300, blank=True)
    pickup_latitude = models.DecimalField(max_digits=8, decimal_places=5, null=True)
    pickup_longitude = models.DecimalField(max_digits=8, decimal_places=5, null=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(fields=["task"], condition=models.Q(ended_at__isnull=True),
                                    name="one_current_direct_assignment"),
            models.UniqueConstraint(fields=["task", "version"], name="direct_assignment_version"),
            models.UniqueConstraint(fields=["task", "request_id"], name="direct_assignment_request"),
        ]


class CustodyEvent(models.Model):
    assignment = models.ForeignKey(Assignment, related_name="events", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    previous_event = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=20)
    reason = models.CharField(max_length=40, blank=True)
    previous_stage = models.CharField(max_length=20)
    stage = models.CharField(max_length=20)
    previous_status = models.CharField(max_length=50)
    status = models.CharField(max_length=50)
    custody = models.CharField(max_length=20)
    device_time = models.DateTimeField(null=True)
    recorded_at = models.DateTimeField(auto_now_add=True)
    private_photo = models.OneToOneField("packages.PrivateMedia", null=True, on_delete=models.PROTECT)
    photo_digest = models.CharField(max_length=64, blank=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(fields=["assignment", "request_id"], name="unique_assignment_action"),
        ]


VEHICLES = [(name, name.title()) for name in ("motorbike", "e-rickshaw", "car", "van", "truck")]
LOADS = [(name, name.title()) for name in ("ordinary", "fragile", "special")]


class VehicleLimits(models.Model):
    class Meta:
        verbose_name_plural = "vehicle limits"

    vehicle = models.OneToOneField(Vehicle, on_delete=models.PROTECT, related_name="limits")
    kind = models.CharField(max_length=20, choices=VEHICLES)
    capacity_kg = models.DecimalField(max_digits=9, decimal_places=2)
    usable_km = models.DecimalField(max_digits=8, decimal_places=2)
    permitted_loads = models.JSONField(help_text='List of permitted classes, e.g. ["ordinary", "fragile", "special"]')

    def clean(self):
        loads = self.permitted_loads
        if not isinstance(loads, list) or not loads or any(
            not isinstance(value, str) or value not in dict(LOADS) for value in loads
        ):
            raise ValidationError("Select valid permitted load classes.")
        if not self.capacity_kg or self.capacity_kg <= 0 or not self.usable_km or self.usable_km <= 0:
            raise ValidationError("Capacity and range must be positive.")

    def __str__(self):
        return str(self.vehicle)


class Zone(models.Model):
    """Each change appends a complete revision under a stable name."""
    name = models.CharField(max_length=100)
    region = models.CharField(max_length=30, choices=[("Greater Accra", "Greater Accra"), ("Ashanti", "Ashanti")])
    restriction = models.CharField(max_length=20, choices=VEHICLES, blank=True,
                                   help_text="Leave blank for a service area. Select a vehicle to exclude it.")
    boundary = models.JSONField(help_text="Polygon vertices as [[latitude, longitude], ...].")
    source = models.CharField(max_length=300)
    verified = models.BooleanField(default=False)
    active = models.BooleanField(default=False)
    fixture = models.BooleanField(default=False, editable=False)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, editable=False, null=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    # Zone rows are immutable revisions. Geometry lives only as long as
    # the ORM objects loaded for this operation.
    @cached_property
    def polygon(self):
        return Polygon(self.boundary)

    @cached_property
    def metric_boundary(self):
        scale = 110000 * cos(radians(max(abs(p[0]) for p in self.boundary)))
        return scale, Polygon([(lat*110000, lon*scale) for lat, lon in self.boundary]).boundary

    def clean(self):
        from .routing import validate_boundary
        validate_boundary(self.boundary)
        if self.active and not (self.verified and self.source.strip()):
            raise ValidationError("Activation requires verified boundary evidence.")
        if self.fixture and self.verified:
            raise ValidationError("Test polygons cannot be verified.")

    def __str__(self):
        return self.name


class RouteReview(models.Model):
    task = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="route_reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)
    pickup_pin = models.JSONField(null=True, blank=True)
    delivery_pin = models.JSONField(null=True, blank=True)
    pickup_estimate = models.JSONField(null=True, blank=True)
    delivery_estimate = models.JSONField(null=True, blank=True)
    pickup_entrance = models.CharField(max_length=200, blank=True)
    delivery_entrance = models.CharField(max_length=200, blank=True)
    pickup_landmark = models.CharField(max_length=200, blank=True)
    delivery_landmark = models.CharField(max_length=200, blank=True)
    waypoints = models.JSONField(blank=True, default=list, help_text="Ordered intermediate road points as [[latitude, longitude], ...].")
    roads_checked = models.BooleanField(default=False, help_text="Confirm the route and access to both entrances.")
    distance_km = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    load_class = models.CharField(max_length=20, choices=LOADS, blank=True)
    measured_kg = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    fit_vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, null=True, blank=True,
                                    help_text="Vehicle checked for bulky loads, dimensions, handling and clarification.")
    notes = models.CharField(max_length=500)

    def clean(self):
        from .routing import valid_point
        for field in ("pickup_pin", "delivery_pin", "pickup_estimate", "delivery_estimate"):
            point = getattr(self, field)
            if point is not None and not valid_point(point):
                raise ValidationError({field: "Enter [latitude, longitude]."})
        if not isinstance(self.waypoints, list) or not all(map(valid_point, self.waypoints)):
            raise ValidationError({"waypoints": "Enter a list of coordinate pairs."})
        for value in (self.measured_kg, self.distance_km):
            if value is not None and value <= 0:
                raise ValidationError("Distance and weight must be positive.")


class Availability(models.Model):
    """One replaceable foreground fix. Never copy coordinates into offer history."""
    driver = models.OneToOneField(Driver, on_delete=models.CASCADE)
    pairing = models.ForeignKey(Pairing, on_delete=models.PROTECT)
    session = models.UUIDField()
    latitude = models.FloatField()
    longitude = models.FloatField()
    accuracy = models.FloatField()
    captured_at = models.DateTimeField(db_index=True)
    received_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()
        verbose_name_plural = "partner availability"
        indexes = [models.Index(fields=["latitude", "longitude"], name="availability_lat_lon")]


class DispatchMode(models.Model):
    zone_name = models.CharField(max_length=100, unique=True)
    shared = models.BooleanField(default=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, editable=False)
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()

    def __str__(self):
        return self.zone_name


class OfferRound(models.Model):
    task = models.ForeignKey(DirectTask, related_name="rounds", on_delete=models.PROTECT)
    review = models.ForeignKey(RouteReview, on_delete=models.PROTECT)
    dispatcher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    released_at = models.DateTimeField(auto_now_add=True)
    zone_name = models.CharField(max_length=100)
    shared = models.BooleanField()
    fingerprint = models.CharField(max_length=64)
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    earnings = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="GHS")
    policy = models.CharField(max_length=40, default="pilot-test-fee-v1")
    batches = models.PositiveSmallIntegerField(default=0)
    next_check = models.DateTimeField(null=True, db_index=True)
    state = models.CharField(max_length=20, default="open")
    exclusions = models.JSONField(default=list)
    reason = models.CharField(max_length=200, blank=True)
    closed_at = models.DateTimeField(null=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT, null=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(fields=["task"], condition=models.Q(state="open"), name="one_open_round"),
        ]


class Offer(models.Model):
    round = models.ForeignKey(OfferRound, related_name="offers", on_delete=models.PROTECT)
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT)
    pairing = models.ForeignKey(Pairing, on_delete=models.PROTECT)
    session = models.UUIDField()
    batch = models.PositiveSmallIntegerField()
    recipients = models.PositiveSmallIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField(db_index=True)
    outcome = models.CharField(max_length=16, default="pending")
    resolved_at = models.DateTimeField(null=True)
    request_id = models.UUIDField(null=True)
    assignment = models.OneToOneField(Assignment, on_delete=models.PROTECT, null=True)
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        default_permissions = ()
        indexes = [
            models.Index(fields=["driver", "outcome", "deadline"], name="driver_inbox"),
            models.Index(fields=["driver", "-resolved_at"], name="driver_recent_outcomes"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["round", "driver"], name="once_per_round"),
            models.UniqueConstraint(fields=["round"], condition=models.Q(outcome="accepted"), name="one_offer_winner"),
            models.UniqueConstraint(fields=["driver", "request_id"], name="driver_response_id"),
            models.CheckConstraint(condition=models.Q(recipients__range=(1, 5)), name="offer_batch_size"),
        ]


class ApproachReview(models.Model):
    """Append-only evidence for one pairing and one reviewed pickup revision."""
    review = models.ForeignKey(RouteReview, on_delete=models.PROTECT, related_name="approaches")
    pairing = models.ForeignKey(Pairing, on_delete=models.PROTECT)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=120)
    reason = models.CharField(max_length=300)
    origin = models.JSONField()
    accuracy = models.FloatField()
    pickup = models.JSONField()
    waypoints = models.JSONField(default=list, blank=True)
    distance_km = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    vehicle_kind = models.CharField(max_length=20)
    zone_key = models.CharField(max_length=64)
    session = models.UUIDField(null=True)

    class Meta:
        default_permissions = ()
        indexes = [models.Index(fields=["review", "pairing", "-id"], name="latest_approach")]


class NavigationApproval(models.Model):
    assignment = models.ForeignKey(Assignment, related_name="navigation", on_delete=models.PROTECT)
    review = models.ForeignKey(RouteReview, on_delete=models.PROTECT)
    evidence = models.ForeignKey(ApproachReview, null=True, on_delete=models.PROTECT)
    vehicle_kind = models.CharField(max_length=20)
    pickup = models.JSONField()
    points = models.JSONField(default=list)
    distance_km = models.FloatField(null=True)
    zone_key = models.CharField(max_length=64)
    approved_at = models.DateTimeField(auto_now_add=True)
    progress_m = models.FloatField(default=0)
    confirmed_at = models.DateTimeField(default=timezone.now)
    withdrawn_at = models.DateTimeField(null=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    withdrawal_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        default_permissions = ()


class NavigationFix(models.Model):
    """One short-lived position per job. No offer availability implied."""
    assignment = models.OneToOneField(Assignment, on_delete=models.CASCADE)
    latitude = models.FloatField()
    longitude = models.FloatField()
    accuracy = models.FloatField()
    captured_at = models.DateTimeField(db_index=True)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        default_permissions = ()
