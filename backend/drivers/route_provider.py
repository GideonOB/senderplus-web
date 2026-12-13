"""Local-only routing contract. No remote services are configured."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class RoadRoute:
    points: list  # complete ordered [lat, lon] geometry including both endpoints
    distance_km: float
    minutes: float | None
    provider: str
    calculated_at: datetime
    verified: bool


def estimate(origin, pickup, vehicle_kind) -> RoadRoute | None:
    """An approved adapter must calculate for this exact origin, pickup and vehicle."""
    return None
