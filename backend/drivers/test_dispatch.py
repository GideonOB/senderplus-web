from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from packages.models import Package, GENERAL_STATUS_ORDER, DOORSTEP_STATUS_ORDER, STATUS_ORDER
from packages.test_bookings import post
from packages.test_general_bookings import GENERAL
from .approach import zone_key
from .routing import active_zones
from .models import ApproachReview
from .management.commands.offer_demo import locate
from .dispatch import assign, before_pickup
from .models import Assignment, Decision, Driver, Pairing, Vehicle, RouteReview, Zone, VehicleLimits

User = get_user_model()


def dispatcher(name):
    user = User.objects.create_user(name, is_staff=True)
    UserRole.objects.create(user=user, role="dispatcher")
    return user


def approved(kind, reviewer):
    user = User.objects.create_user(kind)
    UserRole.objects.create(user=user, role="driver")
    driver = Driver.objects.create(user=user, kind=kind)
    vehicle = Vehicle.objects.create(label=kind + " van")
    VehicleLimits.objects.create(vehicle=vehicle, kind="van", capacity_kg=100, usable_km=90,
                                 permitted_loads=["ordinary"])
    pair = Pairing.objects.create(driver=driver, vehicle=vehicle)
    for subject in ({"driver": driver}, {"vehicle": vehicle}, {"pairing": pair}):
        Decision.objects.create(**subject, outcome="approved", reviewer=reviewer, reason="Fixture approval")
    return pair


def confirm_origin(review, pair):
    lat, lon = review.pickup_pin
    if pair.driver.kind == "partner":
        locate(pair, 0, lat, lon)
        return
    kind = pair.vehicle.limits.kind
    ApproachReview.objects.create(review=review, pairing=pair, reviewer=review.reviewer, accuracy=10,
        origin=[lat + .001, lon], pickup=review.pickup_pin, vehicle_kind=kind, distance_km=1,
        source="Test radio", reason="Test fleet check", zone_key=zone_key(active_zones(), kind))


def reviewed(task, actor):
    Zone.objects.get_or_create(name="Fixture area", region="Greater Accra", source="Test database",
                               active=True, verified=True, boundary=[[5,-1],[6,-1],[6,0],[5,0]])
    review = RouteReview.objects.create(task=task, reviewer=actor, pickup_pin=[5.55555, -0.12345],
                                      delivery_pin=[5.60, -0.15], distance_km=12, roads_checked=True,
                                      load_class="ordinary", notes="Verified test route")
    for pair in Pairing.objects.all():
        confirm_origin(review, pair)
    return review


class HandoffTests(TestCase):
    def setUp(self):
        self.dispatcher = dispatcher("dispatcher")
        self.customer = User.objects.create_user("customer")
        self.a = approved("fleet", self.dispatcher)
        self.b = approved("partner", self.dispatcher)
        self.api = APIClient()
        self.api.force_authenticate(self.customer)
        receipt = post(self.api, uuid4(), GENERAL | {
            "weight_known": "true", "weight": "2", "pickup_gps": "GA-123-4567", "pickup_instructions": "Meet at the blue gate",
        })
        self.assertEqual(receipt.status_code, 200, receipt.data)
        self.task = Package.objects.get(tracking_id=receipt.data["tracking_id"])
        reviewed(self.task, self.dispatcher)
        self.url = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.client.force_login(self.dispatcher)

    def form(self, pair, version, reason=""):
        return dict(pairing_id=pair.pk, version=version, reason=reason, request_id=str(uuid4()))

    def test_booking_to_reassignment(self):
        form = self.form(self.a, 0)
        self.assertContains(self.client.get(self.url), self.a.vehicle.label)
        for _ in range(2):
            self.assertRedirects(self.client.post(self.url, form), self.url)
        first = Assignment.objects.get()
        Assignment.objects.update(assigned_at=timezone.now()-timedelta(days=2))
        self.api.force_authenticate(self.a.driver.user)
        self.assertEqual(self.api.get("/driver/jobs").data, [{"id": first.pk, "tracking": self.task.tracking_id}])
        path = f"/driver/jobs/{first.pk}"
        detail = self.api.get(path).data
        self.assertEqual(detail["pickup"]["address"], GENERAL["sender_address"])
        self.assertEqual(detail["pickup"]["gps"], "GA-123-4567")
        self.assertEqual(detail["pickup"]["instructions"], "Meet at the blue gate")
        self.api.force_authenticate(self.b.driver.user)
        self.assertEqual(self.api.get(path).status_code, 404)
        replacement = self.form(self.b, 1, "Fleet shift ended")
        self.assertRedirects(self.client.post(self.url, replacement), self.url)
        self.assertRedirects(self.client.post(self.url, form), self.url)
        self.assertContains(self.client.post(self.url, form | {"reason": "changed"}), "identifier was already used")
        self.assertContains(self.client.post(self.url, self.form(self.a, 1, "Late form")), "Dispatch has changed")
        self.assertContains(self.client.get(self.url), "Fleet shift ended")
        first.refresh_from_db()
        self.assertIsNotNone(first.ended_at)
        second = Assignment.objects.get(ended_at=None)
        self.assertEqual((second.dispatcher, second.pairing), (self.dispatcher, self.b))
        self.assertEqual(self.api.get("/driver/jobs").data[0]["id"], second.pk)
        self.assertEqual(self.api.get(f"/driver/jobs/{second.pk}").data["pickup"]["pin"], [5.55555, -0.12345])
        self.api.force_authenticate(self.a.driver.user)
        self.assertEqual(self.api.get("/driver/jobs").data, [])
        for job in (first, second):
            self.assertEqual(self.api.get(f"/driver/jobs/{job.pk}").status_code, 404)
        self.task.refresh_from_db()
        self.assertEqual((self.task.booked_by, self.task.status), (self.customer, "booking_received"))
        self.assertEqual(Assignment.objects.count(), 2)

    def test_permissions_and_failing_replacement(self):
        first = assign(self.task.pk, self.dispatcher, self.a.pk, 0, uuid4())
        staff = User.objects.create_user("reviewer", is_staff=True)
        for permission in ("add_decision", "advance_package_status"):
            staff.user_permissions.add(Permission.objects.get(codename=permission))
            self.client.force_login(staff)
            self.assertEqual(self.client.post(self.url, self.form(self.b, 1, "handoff")).status_code, 403)
        self.client.force_login(self.dispatcher)
        for outcome in ("suspended", "expired"):
            now = timezone.now()
            # Supersede the original approval before testing elapsed expiry.
            Decision.objects.filter(pairing=self.b).update(effective_at=now-timedelta(days=3))
            Decision.objects.create(pairing=self.b, reviewer=self.dispatcher, reason="Review",
                outcome="approved" if outcome == "expired" else outcome, effective_at=now-timedelta(days=2),
                expires_at=now-timedelta(days=1) if outcome == "expired" else None)
            with self.assertRaisesMessage(ValidationError, "no longer eligible"):
                assign(self.task.pk, self.dispatcher, self.b.pk, 1, uuid4(), "handoff")
        self.assertEqual(Assignment.objects.get(ended_at=None), first)
        self.api.force_authenticate(self.a.driver.user)
        Decision.objects.create(pairing=self.a, reviewer=self.dispatcher, outcome="suspended", reason="Review")
        self.assertEqual(self.api.get("/driver/jobs").data, [])
        self.assertEqual(self.api.get(f"/driver/jobs/{first.pk}").status_code, 404)

    def test_failure_after_closing_old_assignment_rolls_back(self):
        first = assign(self.task.pk, self.dispatcher, self.a.pk, 0, uuid4())
        with patch.object(Assignment.objects, "create", side_effect=IntegrityError("failed insert")):
            with self.assertRaises(IntegrityError):
                assign(self.task.pk, self.dispatcher, self.b.pk, 1, uuid4(), "Shift change")
        self.assertEqual(Assignment.objects.get(ended_at=None), first)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Assignment.objects.create(task_id=self.task.pk, pairing=self.b, dispatcher=self.dispatcher,
                                      version=2, request_id=uuid4())

    def test_service_pickup_and_completion_boundaries(self):
        first = assign(self.task.pk, self.dispatcher, self.a.pk, 0, uuid4())
        self.api.force_authenticate(self.a.driver.user)
        for service, stages, pre in (("general", GENERAL_STATUS_ORDER, 2), ("doorstep", DOORSTEP_STATUS_ORDER, 1),
                                     ("bus_to_campus", STATUS_ORDER, 1)):
            for i, stage in enumerate(stages):
                self.task.service, self.task.status = service, stage
                self.task.save()
                self.assertEqual(before_pickup(self.task), i < pre)
                if i >= pre:
                    with self.assertRaisesMessage(ValidationError, "past the pre-pickup"):
                        assign(self.task.pk, self.dispatcher, self.b.pk, 1, uuid4(), "handoff")
                self.assertEqual(self.api.get(f"/driver/jobs/{first.pk}").status_code,
                                 404 if stage == stages[-1] else 200)


@skipUnless(connection.vendor == "postgresql", "Concurrent assignments require PostgreSQL row locks")
class CompetingAssignments(TransactionTestCase):
    def test_first_assignment_race(self):
        self.compete(replacing=False)

    def test_two_dispatchers_replace_same_version(self):
        self.compete(replacing=True)

    def compete(self, replacing):
        one, two = dispatcher("one"), dispatcher("two")
        a, b = approved("fleet", one), approved("partner", one)
        task = Package.objects.create(weight=2, weight_known=True, packed_size="small", parcel_count=1)
        reviewed(task, one)
        if replacing:
            assign(task.pk, one, a.pk, 0, uuid4())
        version = int(replacing)
        barrier = Barrier(2)

        def compete(actor):
            try:
                barrier.wait(timeout=10)
                pair = b if replacing or actor == two else a
                assign(task.pk, actor, pair.pk, version, uuid4(), "Cover shift")
                return "assigned"
            except ValidationError as exc:
                return exc.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(compete, [one, two]))
        self.assertCountEqual(outcomes, ["assigned", "Dispatch has changed. Reload the booking before assigning."])
        self.assertEqual(Assignment.objects.count(), version + 1)
        self.assertEqual(Assignment.objects.get(ended_at=None).version, version + 1)
