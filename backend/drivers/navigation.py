"""Assignment-scoped clearance and the latest foreground location only."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from shapely.geometry import LineString, Point

from .approach import boundary_metres, location_error, service_zone, zone_key
from .corridor import locate
from .models import Availability, NavigationFix
from .routing import kilometres


def configuration(zones, pickup, kind):
    area = service_zone(pickup, zones)
    if not area:
        return None
    return zone_key([z for z in zones if z.polygon.intersects(area.polygon)], kind)


def bind(row, review, evidence, approach, zones, fix):
    route = approach.route
    kind = row.pairing.vehicle.limits.kind
    approval = row.navigation.create(
        review=review, evidence=evidence, pickup=review.pickup_pin,
        vehicle_kind=kind, zone_key=configuration(zones, review.pickup_pin, kind),
        points=route.points if route else [], distance_km=route.distance_km if route else None)
    if fix:
        values = {key: getattr(fix, key) for key in
                  ("latitude", "longitude", "accuracy", "captured_at", "received_at")}
    else:
        values = dict(latitude=evidence.origin[0], longitude=evidence.origin[1],
                      accuracy=evidence.accuracy, captured_at=evidence.recorded_at)
    NavigationFix.objects.update_or_create(assignment=row, defaults=values)
    return approval


def latest_fix(row):
    job = NavigationFix.objects.filter(assignment=row).first()
    live = Availability.objects.filter(pairing=row.pairing, driver_id=row.pairing.driver_id).first()
    if live and (not job or (live.captured_at, live.received_at) > (job.captured_at, job.received_at)):
        return live
    return job


def evaluate(row, review, zones, fix=None, confirm=False):
    """After delivery and authorization checks. Persist only on a locked location POST."""
    nav = row.navigation.select_related("evidence").order_by("-pk").first()
    now = timezone.now()
    if fix is None:
        fix = latest_fix(row)
    if not fix or location_error(fix, now):
        return "refresh", None
    origin = [fix.latitude, fix.longitude]
    limits = row.pairing.vehicle.limits
    restrictions = [z for z in zones if z.restriction == limits.kind]
    if any(z.polygon.covers(Point(origin)) for z in restrictions):
        return "restricted", None
    if not nav or nav.withdrawn_at or nav.review_id != review.pk or nav.pickup != review.pickup_pin or (
        nav.vehicle_kind != limits.kind or nav.zone_key != configuration(zones, nav.pickup, limits.kind)
        or now-nav.approved_at > timedelta(seconds=settings.DRIVER_NAV_TTL_SECONDS)
    ):
        return "review", None
    evidence = nav.evidence
    if evidence and evidence.distance_km is not None and (
        nav.points != [evidence.origin, *evidence.waypoints, evidence.pickup]
        or nav.distance_km != float(evidence.distance_km)
    ):
        return "review", None
    area = service_zone(origin, zones)
    if not area or area != service_zone(nav.pickup, zones):
        return "deviation", None
    if fix.accuracy > settings.DRIVER_NAV_ACCURACY_METRES or any(
        boundary_metres(origin, z) <= fix.accuracy*1.01 for z in [area, *restrictions]
    ):
        return "refresh", None

    if nav.points:
        progress = locate(nav.points, origin, fix.accuracy, nav.progress_m,
                          (fix.captured_at-nav.confirmed_at).total_seconds())
        if progress.state not in ("on_route", "approaching"):
            return progress.state, None
        remaining = list(progress.remaining)
        state = progress.state
        distance = max(0, nav.distance_km-progress.metres/1000) + progress.offset/1000
    else:
        if any(area.polygon.intersects(z.polygon) for z in restrictions):
            return "review", None
        remaining = []
        distance = kilometres(origin, nav.pickup)*max(1, settings.DRIVER_APPROACH_FACTOR)
        state = "approaching" if distance <= .1 else "continue"

    path = [origin, *remaining, nav.pickup]
    line = LineString(path)
    if any(z.polygon.intersects(line) for z in restrictions):
        return "restricted", None
    if not area.polygon.covers(line):
        return "review", None
    distance = max(distance, sum(kilometres(a, b) for a, b in zip(path, path[1:])))
    if (distance + float(review.distance_km) + fix.accuracy/1000 +
            max(0, settings.DRIVER_RANGE_RESERVE_KM) >= float(limits.usable_km)):
        return "review", None
    if confirm and nav.points:
        nav.progress_m = progress.metres
        nav.confirmed_at = fix.captured_at
        nav.save(update_fields=["progress_m", "confirmed_at"])
    return state, {"id": nav.pk, "origin": origin, "waypoints": remaining}
