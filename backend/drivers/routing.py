from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Max
from shapely.geometry import LineString, Point, Polygon

from .models import VehicleLimits, Zone

REQUIRED = {
    "Greater Accra": {"Trasacco Valley", "East Legon"},
    "Ashanti": {"Hilltop", "Ahenema Kokoben"},
}


def valid_point(point):
    return (isinstance(point, list) and len(point) == 2 and all(type(n) in (int, float) for n in point)
            and -90 <= point[0] <= 90 and -180 <= point[1] <= 180)


def validate_boundary(points):
    if not isinstance(points, list) or len(points) < 3 or not all(map(valid_point, points)):
        raise ValidationError("Enter at least three [latitude, longitude] points.")
    if not Polygon(points).is_valid:
        raise ValidationError("Check for crossing edges or zero area.")


def active_zones():
    zones = Zone.objects.filter(fixture=settings.DRIVER_TEST_ZONES)
    latest = zones.values("name").annotate(latest=Max("pk")).values("latest")
    return zones.filter(pk__in=latest, active=True, verified=not settings.DRIVER_TEST_ZONES).exclude(source="")


def kilometres(start, end):
    lat, lon = map(radians, start)
    other_lat, other_lon = map(radians, end)
    a = sin((other_lat-lat)/2)**2 + cos(lat)*cos(other_lat)*sin((other_lon-lon)/2)**2
    return 12742 * asin(sqrt(min(1, a)))


@dataclass(frozen=True)
class Assessment:
    state: str
    reason: str

    def __str__(self):
        return f"{self.state}: {self.reason}"


def assess(task, vehicle, review, zones=None):
    try:
        limits = vehicle.limits
    except VehicleLimits.DoesNotExist:
        return Assessment("Review", "vehicle type, permitted loads, capacity and range required.")
    if not review:
        return Assessment("Review", "confirm both stops, route and load.")
    concerns = []
    points = [review.pickup_pin, review.delivery_pin]
    route = None
    if all(points):
        route = LineString([points[0], *review.waypoints, points[1]])
    else:
        concerns.append("confirm both stop pins")
    covered = [set(), set()]
    evidence = set()
    if zones is None:
        zones = active_zones()
    for zone in zones:
        polygon = Polygon(zone.boundary)
        if zone.restriction == limits.kind:
            evidence.add((zone.region, zone.name))
            if any(point and polygon.covers(Point(point)) for point in points) or (route and polygon.intersects(route)):
                return Assessment("Blocked", f"{limits.kind} exclusion at {zone.name}.")
        elif not zone.restriction:
            for i, point in enumerate(points):
                if point and polygon.covers(Point(point)):
                    covered[i].add(zone.region)
    if any(len(regions) != 1 for regions in covered):
        concerns.append("verify service coverage at both stops")
    if limits.kind == "e-rickshaw":
        for region, names in REQUIRED.items():
            if any(region in regions for regions in covered) and any((region, name) not in evidence for name in names):
                concerns.append(f"missing {region} exclusion evidence")
    if not review.roads_checked:
        concerns.append("verify road access")
    if not review.distance_km:
        concerns.append("confirm route length")
    elif review.distance_km > limits.usable_km:
        return Assessment("Blocked", "route exceeds usable range.")
    elif route:
        path = list(route.coords)
        minimum = sum(kilometres(a, b) for a, b in zip(path, path[1:]))
        if float(review.distance_km) + 0.01 < minimum:
            concerns.append("route length is shorter than the recorded path")
    if not review.load_class:
        concerns.append("classify the load")
    elif review.load_class not in limits.permitted_loads:
        return Assessment("Blocked", "load class is not permitted.")
    weight = review.measured_kg or (task.weight if task.weight_known else None)
    if not weight or weight <= 0:
        concerns.append("establish total weight")
    elif max(weight, task.weight or 0) > limits.capacity_kg:
        return Assessment("Blocked", "load exceeds weight capacity.")
    if (task.clarification_required or not task.weight_known or task.dimensions or task.handling or
            task.packed_size not in ("envelope", "small", "medium") or not task.parcel_count):
        if review.fit_vehicle_id != vehicle.pk:
            concerns.append("check size, handling and fit for this vehicle")
    if concerns:
        return Assessment("Review", ", ".join(concerns) + ".")
    return Assessment("Eligible", "confirmed stops, route, load and range checked.")
