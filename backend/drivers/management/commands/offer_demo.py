from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import UserRole
from drivers.approach import location_error
from drivers.models import Availability, Decision, DirectTask, Driver, Pairing, RouteReview, Vehicle, VehicleLimits


def create_partner(actor, name, kind="van"):
    user = get_user_model().objects.create_user(name)
    UserRole.objects.create(user=user, role="driver")
    driver = Driver.objects.create(user=user, kind="partner")
    vehicle = Vehicle.objects.create(label=f"{name} {kind}")
    VehicleLimits.objects.create(vehicle=vehicle, kind=kind, capacity_kg=75, usable_km=80,
                                 permitted_loads=["ordinary"])
    pair = Pairing.objects.create(driver=driver, vehicle=vehicle)
    for subject in ({"driver": driver}, {"vehicle": vehicle}, {"pairing": pair}):
        Decision.objects.create(**subject, outcome="approved", reviewer=actor, reason="Fictional test approval")
    return pair


def locate(pair, index, lat=5.51, lon=-0.19):
    current = Availability.objects.filter(driver=pair.driver, pairing=pair).first()
    session = current.session if current and not location_error(current, timezone.now()) else uuid4()
    return Availability.objects.update_or_create(driver=pair.driver, defaults=dict(
        pairing=pair, latitude=lat + index * .005, longitude=lon, accuracy=12,
        captured_at=timezone.now(), session=session))[0]


def booking(actor, lat=5.51, lon=-0.19, restricted=False):
    task = DirectTask.objects.create(package_name="Demo parcel", sender_address="Private demo gate",
        recipient_address="Private demo office", sender_phone="0000000000", package_type="Private item",
        service="general", status="booking_received", weight=2, weight_known=True, parcel_count=1, packed_size="small")
    RouteReview.objects.create(task=task, reviewer=actor, pickup_pin=[lat, lon],
        delivery_pin=[lat, lon + .07], waypoints=[[lat + .025, lon + .025]] if restricted else [],
        distance_km=15, roads_checked=True, load_class="ordinary", notes="Synthetic route")
    return task


class Command(BaseCommand):
    help = "Populate an isolated development database with fictional partners and immediate jobs."

    def add_arguments(self, parser):
        parser.add_argument("--refresh", action="store_true")

    @transaction.atomic
    def handle(self, **options):
        if not (settings.DEBUG and settings.DRIVER_TEST_ZONES and
                settings.DATABASES["default"]["HOST"] in ("", "localhost", "127.0.0.1")):
            raise CommandError("Only local DEBUG databases with DRIVER_TEST_ZONES enabled.")
        name = "demo-dispatch"
        users = get_user_model().objects
        if options["refresh"]:
            actor = users.get(username=name)
        else:
            if users.filter(username=name).exists():
                raise CommandError("Demo exists. Use --refresh for new fixes.")
            actor = users.create_user(name, is_staff=True, is_superuser=False)
            UserRole.objects.create(user=actor, role="dispatcher")
        for city, lat, lon in (("accra", 5.51, -.19), ("ashanti", 6.61, -1.69)):
            for i in range(6):
                username = f"demo-{city}-{i}"
                pair = (Pairing.objects.get(driver__user__username=username) if options["refresh"]
                        else create_partner(actor, username, "van" if i else "e-rickshaw"))
                locate(pair, i, lat, lon)
            if not options["refresh"]:
                for i in range(5):
                    task = booking(actor, lat, lon, restricted=i == 4)
                    self.stdout.write(f"{city} {'restricted' if i == 4 else 'ordinary'} {task.tracking_id}")
