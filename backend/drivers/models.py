from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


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
