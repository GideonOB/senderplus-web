"""Database shortlist. A future geography backend can replace ordered_nearby."""
from math import asin, cos, degrees, radians, sin

from django.db.models import F, Q
from django.db.models.functions import Cos, Power, Radians, Sin


def bounds(point, radius):
    lat, lon = point
    angle = radius / 6371
    span = degrees(angle) + 1e-9
    box = Q(latitude__range=(lat-span, lat+span))
    if abs(lat) + span >= 90:
        return box
    # Longitude extremum of a spherical cap, not a constant km/degree.
    width = degrees(asin(min(1, sin(angle)/cos(radians(lat))))) + 1e-9
    left, right = lon-width, lon+width
    longitudes = Q(longitude__range=(left, right))
    if left < -180:
        longitudes |= Q(longitude__gte=left+360)
    if right > 180:
        longitudes |= Q(longitude__lte=right-360)
    return box & longitudes


def ordered_nearby(pool, pickup, radius, service):
    lat, lon = pickup
    south, west, north, east = service.polygon.bounds
    # The haversine term is monotone in great-circle distance. Recheck
    # the exact radius in Python before any detailed assessment.
    arc = (Power(Sin(Radians(F("latitude")-lat)/2), 2)
           + cos(radians(lat))*Cos(Radians("latitude"))*Power(Sin(Radians(F("longitude")-lon)/2), 2))
    return pool.filter(bounds(pickup, radius), latitude__range=(south, north),
                       longitude__range=(west, east)).alias(arc=arc).order_by("arc", "driver_id")
