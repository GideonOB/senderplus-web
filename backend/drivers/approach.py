"""Driver-to-pickup checks shared by offers, manual dispatch and navigation."""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import json
from math import cos, isfinite, radians

from django.conf import settings
from django.utils import timezone
from shapely.geometry import LineString, Point, Polygon

from . import route_provider
from .models import Availability, Driver
from .routing import REQUIRED, active_zones, kilometres, valid_point


def location_error(fix, now):
    cutoff = now - timedelta(seconds=settings.DRIVER_LOCATION_SECONDS)
    if fix.captured_at < cutoff or fix.captured_at > now + timedelta(seconds=10) or (
            fix.received_at and fix.received_at < cutoff):
        return "Location is stale. Refresh GPS and check device time."
    if not 0 < fix.accuracy <= settings.DRIVER_ACCURACY_METRES:
        return "GPS accuracy is poor. Move into open space and retry."
    return ""


def service_zone(point, zones):
    matches = [zone for zone in zones if not zone.restriction and zone.region in REQUIRED
               and point and Polygon(zone.boundary).covers(Point(point))]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class Approach:
    state: str
    reason: str
    route: route_provider.RoadRoute | None = None
    minutes: float | None = None

    def navigation(self):
        if not self.route:
            return None
        points = self.route.points
        return {"id": sha256(json.dumps(points).encode()).hexdigest(),
                "origin": points[0], "waypoints": points[1:-1]}


def zone_key(zones, kind):
    # Revisions are immutable. Include geometry too for replaced fixture data.
    config = sorted((z.pk, z.region, z.restriction, z.boundary) for z in zones if kind is None or z.restriction in ("", kind))
    return sha256(json.dumps(config).encode()).hexdigest()


def boundary_metres(origin, boundary):
    # Conservative local tangent-plane scales for Ghana. Longitude contracts
    # with latitude. Use the smallest scale along the polygon and a 1% buffer.
    lat, lon = origin
    scale = 110000 * cos(radians(max(abs(p[0]) for p in [origin, *boundary])))
    ring = Polygon([((x-lat)*110000, (y-lon)*scale) for x, y in boundary])
    return ring.boundary.distance(Point(0, 0))


def current_approach(review, pair):
    fix = Availability.objects.filter(driver_id=pair.driver_id).first()
    return assess_approach(review, pair, fix, list(active_zones()))


def latest_reviews(review):
    rows = review.approaches.order_by("pk")
    return {row.pairing_id: row for row in rows}


_LOOKUP = object()


def assess_approach(review, pair, fix, zones, evidence=_LOOKUP):
    """Called after the delivery assessment confirms pins and vehicle limits."""
    now = timezone.now()
    limits = pair.vehicle.limits
    kind = limits.kind
    pickup = review.pickup_pin
    if evidence is _LOOKUP:
        evidence = review.approaches.filter(pairing=pair).order_by("-pk").first()
    if pair.driver.kind == Driver.Kind.PARTNER:
        if not fix or fix.pairing_id != pair.pk:
            return Approach("Review", "Partner offline or selected vehicle changed. Refresh location.")
        if error := location_error(fix, now):
            return Approach("Review", error)
        origin, accuracy = [fix.latitude, fix.longitude], fix.accuracy
    else:
        # Fleet has no partner availability. Staff must confirm the live origin.
        if not evidence or (now-evidence.recorded_at).total_seconds() > settings.DRIVER_LOCATION_SECONDS:
            return Approach("Review", "Confirm a fresh fleet origin and approach.")
        origin, accuracy = evidence.origin, evidence.accuracy

    if not 0 < accuracy <= settings.DRIVER_ACCURACY_METRES:
        return Approach("Review", "Insufficient origin accuracy.")
    area = service_zone(origin, zones)
    if not area or area != service_zone(pickup, zones):
        return Approach("Review", "Outside pickup service area or coverage ambiguous.")
    coverage = Polygon(area.boundary)
    restrictions = [z for z in zones if z.restriction == kind and coverage.intersects(Polygon(z.boundary))]
    for zone in restrictions:
        if Polygon(zone.boundary).covers(Point(origin)):
            return Approach("Blocked", f"Driver inside restricted vehicle zone: {zone.name}.")
    for zone in [area, *restrictions]:
        if boundary_metres(origin, zone.boundary) <= accuracy * 1.01:
            return Approach("Review", f"GPS uncertainty near boundary: {zone.name}. Refresh location.")

    distance = kilometres(origin, pickup)
    delivery = float(review.distance_km)
    available = float(limits.usable_km)
    if distance + delivery > available:
        return Approach("Blocked", "Insufficient combined range including approach.")

    if evidence:
        if (evidence.review_id != review.pk or evidence.pairing_id != pair.pk or evidence.pickup != pickup
                or evidence.vehicle_kind != kind or evidence.zone_key != zone_key(zones, kind)
                or evidence.session != (fix.session if fix else None)):
            return Approach("Review", "Approach evidence changed. Verify pairing, pickup and zones again.")
        if kilometres(origin, evidence.origin)*1000 > settings.DRIVER_ORIGIN_TOLERANCE_M:
            return Approach("Review", "Driver moved beyond the reviewed origin. Verify approach again.")
    if evidence and evidence.distance_km is not None:
        route = route_provider.RoadRoute([evidence.origin, *evidence.waypoints, pickup],
            float(evidence.distance_km), None, evidence.source, evidence.recorded_at, True)
    else:
        route = route_provider.estimate(origin, pickup, kind)

    if route:
        if not route.verified or not route.provider or not timezone.is_aware(route.calculated_at):
            return Approach("Review", "Approach requires route verification.")
        if not 0 <= (timezone.now()-route.calculated_at).total_seconds() <= settings.DRIVER_APPROACH_TTL_SECONDS:
            return Approach("Review", "Approach evidence expired. Verify route again.")
        if (len(route.points) < 2 or not all(map(valid_point, route.points)) or route.points[-1] != pickup
                or route.points[0] != (evidence.origin if evidence else origin)):
            return Approach("Review", "Approach geometry does not match this trip.")
        path = LineString([origin, *route.points])
        for zone in restrictions:
            if path.intersects(Polygon(zone.boundary)):
                return Approach("Blocked", f"Restricted road on approach: {zone.name}.")
        if not coverage.covers(path):
            return Approach("Review", "Verify approach service coverage.")
        minimum = sum(kilometres(a, b) for a, b in zip(route.points, route.points[1:]))
        if not isfinite(route.distance_km) or route.distance_km < 0 or route.distance_km + .01 < minimum:
            return Approach("Review", "Road distance shorter than approach geometry.")
        estimate = max(minimum, route.distance_km) + kilometres(origin, route.points[0])
        if estimate + delivery > available:
            return Approach("Blocked", "Insufficient combined range including reviewed approach.")
    else:
        direct = LineString([origin, pickup])
        if any(direct.intersects(Polygon(z.boundary)) for z in restrictions):
            return Approach("Review", "Straight-line approach intersects an exclusion. Verify a detour.")
        if restrictions or not coverage.covers(direct):
            return Approach("Review", "Approach requires route verification.")
        estimate = distance * max(1, settings.DRIVER_APPROACH_FACTOR)

    if estimate + delivery + accuracy / 1000 + max(0, settings.DRIVER_RANGE_RESERVE_KM) >= available:
        return Approach("Review", "Combined approach and delivery range needs a safety margin.")
    minutes = route.minutes if route and route.minutes and isfinite(route.minutes) and route.minutes > 0 else None
    return Approach("Eligible", "Approach and combined range checked.", route, minutes)
