"""Offer filters shared by ranking, inbox and final claim. No customer text here."""
import hashlib
import json
from datetime import timedelta
from itertools import islice

from django.conf import settings
from django.db.models import Case, Exists, F, OuterRef, Value, When
from django.utils import timezone

from packages.models import TERMINAL_STATUSES
from packages.serializers import CONTENTS
from .geographic import ordered_nearby
from accounts.models import UserRole
from .eligibility import current_state
from .models import Assignment, Availability, Driver, LOADS
from .approach import assess_approach, latest_reviews, service_zone
from .routing import active_zones, assess, kilometres


def commitments():
    return Assignment.objects.filter(ended_at=None).exclude(task__status__in=TERMINAL_STATUSES)


def fixes():
    # Correlate directly on this position. A nested EXISTS over all approved
    # pairings can make PostgreSQL build a nationwide eligibility hash first.
    now = timezone.now()
    roles = UserRole.objects.filter(user_id=OuterRef("driver__user_id"), role=UserRole.Role.DRIVER)
    return Availability.objects.select_related("pairing__vehicle__limits", "driver__user", "pairing__driver").alias(
        role_ok=Exists(roles),
        driver_state=current_state("driver", "driver_id", now),
        vehicle_state=current_state("vehicle", "pairing__vehicle_id", now),
        pairing_state=current_state("pairing", "pairing_id", now),
    ).annotate(
        approved=Case(When(driver__user__is_active=True, role_ok=True, pairing__driver_id=F("driver_id"),
                           driver_state="approved", vehicle_state="approved", pairing_state="approved",
                           then=True), default=False),
        busy=Exists(commitments().filter(pairing__driver_id=OuterRef("driver_id"))),
    )


def fingerprint(task, review):
    # A quote is bound to this revision and the load/stops it reviewed.
    fields = ("status", "service", "weight", "weight_known", "parcel_count", "dimensions", "handling",
              "clarification_required", "packed_size", "package_type", "sender_address", "recipient_address",
              "pickup_area", "delivery_area", "pickup_gps", "delivery_gps", "pickup_instructions", "delivery_instructions")
    data = [review.pk, review.pickup_pin, review.delivery_pin, review.waypoints, review.distance_km,
            review.load_class, review.measured_kg, review.fit_vehicle_id, *(getattr(task, field) for field in fields)]
    return hashlib.sha256(json.dumps(data, default=str).encode()).hexdigest()


class Match:
    def __init__(self, task, zones=None):
        self.task = task
        self.evidence = None
        if hasattr(task, "latest_review"):
            self.review = next(iter(task.latest_review), None)
        else:
            self.review = task.route_reviews.order_by("-pk").first()
        self.zones = list(active_zones()) if zones is None else zones
        if self.review:
            self.pickup = service_zone(self.review.pickup_pin, self.zones)
            self.delivery = service_zone(self.review.delivery_pin, self.zones)

    def ready(self):
        return bool(self.review and self.pickup and self.delivery and self.review.roads_checked
                    and self.review.distance_km and self.review.load_class in dict(LOADS) and self.task.parcel_count)

    def current(self, wave):
        return (self.ready() and self.pickup.name == wave.zone_name
                and fingerprint(self.task, self.review) == wave.fingerprint)

    def exclusion(self, fix, offer=None):
        if not fix or (offer and (fix.session != offer.session or fix.pairing_id != offer.pairing_id)):
            return "Offline or vehicle changed"
        if not fix.approved or fix.driver.kind != Driver.Kind.PARTNER:
            return "Approval changed"
        if fix.busy or settings.DRIVER_ACTIVE_LIMIT < 1:
            return "Current job or intake paused"
        origin = [fix.latitude, fix.longitude]
        fix.distance = kilometres(origin, self.review.pickup_pin)
        vehicle = fix.pairing.vehicle
        result = assess(self.task, vehicle, self.review, self.zones)
        if result.state != "Eligible":
            return str(result)
        if self.evidence is None:
            self.evidence = latest_reviews(self.review, [fix.pairing_id])
        approach = assess_approach(self.review, fix.pairing, fix, self.zones, self.evidence.get(fix.pairing_id))
        if approach.state != "Eligible":
            return f"{approach.state}: {approach.reason}"
        if fix.distance > settings.DRIVER_RADIUS_KM:
            return "Outside search radius"
        fix.minutes = approach.minutes
        return ""

    def pool(self, wave):
        now = timezone.now()
        cutoff = now - timedelta(seconds=settings.DRIVER_LOCATION_SECONDS)
        pool = fixes().filter(
            driver__kind=Driver.Kind.PARTNER, approved=True, busy=False,
            accuracy__gt=0, accuracy__lte=settings.DRIVER_ACCURACY_METRES,
            captured_at__range=(cutoff, now+timedelta(seconds=10)), received_at__gte=cutoff,
        ).exclude(driver_id__in=wave.offers.values("driver_id"))
        # The WHERE predicates already enforce these. Avoid repeating correlated
        # subqueries in SELECT. Acceptance loads independently using fixes().
        pool = pool.annotate(approved=Value(True), busy=Value(False))
        return ordered_nearby(pool, self.review.pickup_pin, settings.DRIVER_RADIUS_KM, self.pickup)

    def ranked(self, wave, limit):
        nearest, fastest, excluded = [], [], {}
        use_time = True
        self.retrieved = 0
        size = max(1, settings.DRIVER_MATCH_BATCH)
        rows = self.pool(wave).iterator(chunk_size=size)
        try:
            while batch := list(islice(rows, size)):
                self.retrieved += len(batch)
                close = [f for f in batch if kilometres([f.latitude, f.longitude],
                         self.review.pickup_pin) <= settings.DRIVER_RADIUS_KM]
                if not close:
                    break
                self.evidence = latest_reviews(self.review, [f.pairing_id for f in close])
                for fix in close:
                    reason = self.exclusion(fix)
                    if reason:
                        if len(excluded) < 20:
                            excluded[str(fix.driver_id)] = reason
                        continue
                    nearest.append(fix)
                    nearest.sort(key=lambda f: (f.distance, f.driver_id))
                    del nearest[limit:]
                    use_time = use_time and fix.minutes is not None
                    if use_time:
                        fastest.append(fix)
                        fastest.sort(key=lambda f: (f.minutes, f.distance, f.driver_id))
                        del fastest[limit:]
                # When any eligible ETA is missing the ranking is entirely by
                # distance. Otherwise a later candidate could still be faster.
                if not use_time and len(nearest) == limit:
                    break
        finally:
            rows.close()
        wave.exclusions.append(excluded)
        return fastest if use_time else nearest

    def preview(self, offer, fix):
        # Only service polygon labels, reviewed enums and numeric/boolean fields.
        task = self.task
        size = task.packed_size if task.packed_size in ("envelope", "small", "medium", "large", "bulky") else "fit reviewed"
        return dict(id=offer.pk, pickup=self.pickup.name, delivery=self.delivery.name,
                    category=task.package_type if task.package_type in CONTENTS else "parcel",
                    load=self.review.load_class, count=task.parcel_count, size=size,
                    weight_kg=self.review.measured_kg or task.weight,
                    special_handling=bool(task.handling), proximity_km=round(fix.distance * 2) / 2,
                    pickup_minutes=fix.minutes, route_km=self.review.distance_km,
                    earnings=str(offer.round.earnings), currency=offer.round.currency,
                    deadline=offer.deadline, others=offer.recipients - 1)
