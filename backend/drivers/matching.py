"""Offer filters shared by ranking, inbox and final claim. No customer text here."""
import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.db.models import Exists, OuterRef
from django.utils import timezone
from shapely.geometry import Point, Polygon

from packages.models import TERMINAL_STATUSES
from packages.serializers import CONTENTS
from .eligibility import eligible_pairings
from .models import Assignment, Availability, Driver, LOADS
from .routing import REQUIRED, active_zones, assess, kilometres


def commitments():
    return Assignment.objects.filter(ended_at=None).exclude(task__status__in=TERMINAL_STATUSES)


def location_error(fix, now):
    cutoff = now - timedelta(seconds=settings.DRIVER_LOCATION_SECONDS)
    if fix.captured_at < cutoff or fix.captured_at > now + timedelta(seconds=10) or (
            fix.received_at and fix.received_at < cutoff):
        return "Location is stale. Refresh GPS and check device time."
    if not 0 < fix.accuracy <= settings.DRIVER_ACCURACY_METRES:
        return "GPS accuracy is poor. Move into open space and retry."
    return ""


def fixes():
    return Availability.objects.select_related("pairing__vehicle__limits", "driver__user").annotate(
        approved=Exists(eligible_pairings().filter(pk=OuterRef("pairing_id"), driver_id=OuterRef("driver_id"))),
        busy=Exists(commitments().filter(pairing__driver_id=OuterRef("driver_id"))),
    )


def service_zone(point, zones):
    matches = [zone for zone in zones if not zone.restriction and zone.region in REQUIRED
               and point and Polygon(zone.boundary).covers(Point(point))]
    return matches[0] if len(matches) == 1 else None


def pickup_minutes(origin, destination):
    """Future provider adapter. Return None unless a reliable road ETA exists."""
    return None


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
        error = location_error(fix, timezone.now())
        if error:
            return error
        origin = [fix.latitude, fix.longitude]
        if service_zone(origin, self.zones) != self.pickup:
            return "Outside pickup service area"
        fix.distance = kilometres(origin, self.review.pickup_pin)
        if fix.distance > settings.DRIVER_RADIUS_KM:
            return "Outside search radius"
        vehicle = fix.pairing.vehicle
        result = assess(self.task, vehicle, self.review, self.zones)
        if result.state != "Eligible":
            return str(result)
        if fix.distance + float(self.review.distance_km) > float(vehicle.limits.usable_km):
            return "Insufficient range including approach"
        fix.minutes = pickup_minutes(origin, self.review.pickup_pin)
        return ""

    def ranked(self, wave, limit):
        candidates = []
        excluded = {}
        pool = fixes().exclude(driver_id__in=wave.offers.values("driver_id")).order_by("driver_id")
        for fix in pool.iterator(chunk_size=200):
            reason = self.exclusion(fix)
            if reason:
                excluded[str(fix.driver_id)] = reason
            else:
                candidates.append(fix)
        # Never compare unlike units in a partially estimated batch.
        use_time = all(f.minutes is not None for f in candidates)
        candidates.sort(key=lambda f: (f.minutes if use_time else f.distance, f.distance, f.driver_id))
        wave.exclusions.append(excluded)
        return candidates[:limit]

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
