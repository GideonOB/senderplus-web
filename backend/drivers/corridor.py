"""Project a single fix onto an ordered local route. No location history."""
from dataclasses import dataclass
from math import cos, hypot, radians

from django.conf import settings

from .routing import kilometres


@dataclass(frozen=True)
class Progress:
    state: str
    segment: int = 0
    offset: float = 0
    metres: float = 0
    remaining: tuple = ()
    remaining_m: float = 0


def project(a, b):
    # Closest point on a segment relative to the origin of a local metre plane.
    x, y = a
    dx, dy = b[0]-x, b[1]-y
    fraction = min(1, max(0, -(x*dx+y*dy)/(dx*dx+dy*dy or 1)))
    return hypot(x+fraction*dx, y+fraction*dy), fraction


def locate(points, origin, accuracy, previous, elapsed):
    tolerance = settings.DRIVER_CORRIDOR_METRES
    if accuracy > settings.DRIVER_NAV_ACCURACY_METRES or accuracy <= 0:
        return Progress("refresh")
    lat, lon = origin
    scale = 6371000*radians(1)
    xy = [((x-lat)*scale, (y-lon)*scale*cos(radians(lat))) for x, y in points]
    distances = [0.]
    projections = []
    for i, (a, b) in enumerate(zip(xy, xy[1:])):
        length = kilometres(points[i], points[i+1])*1000
        gap, t = project(a, b)
        projections.append((gap, distances[-1]+t*length, i))
        distances.append(distances[-1]+length)
    nearest = min(g for g, _, _ in projections)
    if nearest > tolerance + accuracy:
        return Progress("deviation", offset=nearest)
    if nearest + accuracy > tolerance:
        return Progress("refresh", offset=nearest)

    # Do not jump branches at a crossing or on a parallel return leg.
    reach = previous + max(0, elapsed)*settings.DRIVER_NAV_MAX_SPEED_MPS + tolerance + accuracy
    nearby = [(gap, at, i) for gap, at, i in projections if gap <= nearest + accuracy
              and previous-tolerance-accuracy <= at <= reach]
    if not nearby:
        return Progress("review", offset=nearest)
    gap, at, index = min(nearby)
    if any(abs(at-other) > 2*tolerance for _, other, _ in nearby):
        return Progress("review", offset=nearest)
    if gap + accuracy > tolerance:
        return Progress("refresh", offset=gap)

    # Reconstruct the last confirmed point from a scalar, never a trail.
    # A missed turn cannot be inferred just from proximity to a later segment.
    start = next((i for i, end in enumerate(distances[1:]) if end >= previous), len(xy)-2)
    if any(distances[i+1]-distances[i] > settings.DRIVER_NAV_MAX_SEGMENT_M
           for i in range(min(start, index), index+1)):
        return Progress("review", offset=gap)
    ratio = (previous-distances[start]) / (distances[start+1]-distances[start] or 1)
    anchor = tuple(a+(b-a)*ratio for a, b in zip(xy[start], xy[start+1]))
    fraction = 0
    for j in range(start+1, index+1):
        x, y = xy[j]
        miss, part = project((anchor[0]-x, anchor[1]-y), (-x, -y))
        if miss + accuracy > tolerance or part < fraction:
            return Progress("review", offset=gap)
        fraction = part
    # Keep a waypoint until its projection has been reached or an
    # unambiguous onward segment confirms passage.
    confirmed = max(previous, at)
    remaining = tuple(p for p, end in zip(points[1:-1], distances[1:-1]) if end > confirmed)
    length = distances[-1]-at+gap
    state = "approaching" if length <= 100 and not remaining else "on_route"
    return Progress(state, index, gap, confirmed, remaining, length)
