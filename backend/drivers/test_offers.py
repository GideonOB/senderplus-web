from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .dispatch import assign
from .management.commands.offer_demo import booking, create_partner, locate
from .models import Assignment, Availability, Decision, DispatchMode, Offer, OfferRound, Pairing, VehicleLimits
from .route_provider import RoadRoute
from .offers import operate, process_due, respond
from .test_dispatch import dispatcher, User


class Pilot:
    fixtures = ["test_zones.json"]

    def setUp(self):
        self.staff = dispatcher("dispatch")
        self.task = booking(self.staff)
        self.pairs = [create_partner(self.staff, str(i)) for i in range(6)]
        self.a, self.b = self.pairs[:2]
        for i, pair in enumerate(self.pairs):
            locate(pair, i)
        self.api = APIClient()
        self.api.force_authenticate(self.a.driver.user)

    def share(self):
        DispatchMode.objects.create(zone_name="Greater Accra TEST service", shared=True, actor=self.staff)

    def release(self, task=None):
        return operate((task or self.task).pk, self.staff, 0, Decimal("10.10"))

    def expire(self):
        past = timezone.now() - timedelta(seconds=1)
        Offer.objects.update(deadline=past)
        OfferRound.objects.update(next_check=past)

    def accept(self, offer):
        return respond(offer.driver, offer.pk, "accepted", uuid4()).outcome


@override_settings(DRIVER_TEST_ZONES=True)
class OfferTests(Pilot, TestCase):
    def test_availability(self):
        path = "/driver/availability"
        def send(**data):
            return self.api.post(path, data, format="json")
        self.assertEqual(send(offline=True).status_code, 200)
        fields = dict(latitude=5.51, longitude=-.19, captured_at=timezone.now().isoformat(), accuracy=9)
        self.assertEqual(send(**fields, vehicle=self.b.vehicle_id).status_code, 403)
        fields["vehicle"] = self.a.vehicle_id
        self.assertEqual(send(**(fields | {"accuracy": 400})).status_code, 400)
        session = send(**fields).data["session"]
        self.assertTrue(self.api.get("/driver/offers").data["online"])
        self.assertEqual(send(offline=True).status_code, 200)
        self.assertEqual(send(**fields, session=str(session)).status_code, 409)
        Decision.objects.create(driver=self.a.driver, outcome="suspended", reviewer=self.staff, reason="hold")
        self.assertEqual(send(**fields).status_code, 403)

    def test_rank_ignore_and_restart(self):
        wave = self.release()
        first = wave.offers.get()
        self.assertEqual(first.driver, self.a.driver)
        self.assertAlmostEqual((first.deadline-first.sent_at).total_seconds(), 150, delta=1)
        key = uuid4()
        for _ in range(2):
            self.assertEqual(respond(first.driver, first.pk, "ignored", key).outcome, "ignored")
        self.assertEqual(wave.offers.get(outcome="pending").driver, self.b.driver)
        self.expire()
        process_due(10)
        process_due(10)
        self.assertEqual(wave.offers.count(), 3)
        self.assertEqual(wave.offers.get(outcome="pending").driver, self.pairs[2].driver)

    @patch("drivers.route_provider.estimate")
    def test_reliable_time_ranks_first(self, provider):
        times = iter([20, 10, 12, 14, 15, 13])
        provider.side_effect = lambda start, end, kind: RoadRoute(
            [start, end], 5, next(times), "Fixture", timezone.now()-timedelta(seconds=1), True)
        self.assertEqual(self.release().offers.get().driver, self.b.driver)

    def test_ignored_shared_and_loser(self):
        self.share()
        wave = self.release()
        group = list(wave.offers.order_by("pk"))
        self.assertEqual(len(group), 5)
        self.assertEqual(self.api.get("/driver/offers").data["offers"][0]["others"], 4)
        respond(self.a.driver, group[0].pk, "ignored", uuid4())
        self.assertEqual(wave.offers.filter(outcome="pending").count(), 4)
        self.assertEqual(self.accept(group[1]), "accepted")
        self.assertEqual(self.accept(group[2]), "lost")
        self.assertFalse(wave.offers.filter(outcome="pending").exists())

    def test_quoted_privacy_and_retry(self):
        wave = self.release()
        row = wave.offers.get()
        inbox = self.api.get("/driver/offers")
        for text in [b"Private", b"0000000000", b"5.51", b"tracking", b"address", b"instructions"]:
            self.assertNotIn(text, inbox.content)
        self.assertEqual(inbox.data["offers"][0]["earnings"], "6.57")
        path = f"/driver/offers/{row.pk}"
        body = {"action": "accept", "request_id": str(uuid4())}
        self.api.force_authenticate(self.b.driver.user)
        self.assertEqual(self.api.post(path+"/respond", body, format="json").status_code, 403)
        self.api.force_authenticate(self.a.driver.user)
        with override_settings(DRIVER_SHARE_PERCENT=60):
            for _ in range(2):
                self.assertEqual(self.api.post(path+"/respond", body, format="json").data["outcome"], "accepted")
        receipt = path+"/responses/"+body["request_id"]
        self.assertEqual(self.api.get(receipt).data["outcome"], "accepted")
        self.assertEqual(self.api.post(path+"/respond", body | {"action": "ignore"}, format="json").status_code, 409)
        job = Assignment.objects.get()
        self.assertEqual(job.offer.round.earnings, Decimal("6.57"))
        self.assertEqual(self.api.get(f"/driver/jobs/{job.pk}").status_code, 200)
        self.api.post("/driver/availability", {"offline": True}, format="json")
        self.assertEqual(self.api.get(f"/driver/jobs/{job.pk}").status_code, 200)
        assign(self.task.pk, self.staff, self.b.pk, 1, uuid4(), "Takeover")
        self.assertEqual(self.api.get(f"/driver/jobs/{job.pk}").status_code, 404)

    def test_exclusions_and_escalation(self):
        Availability.objects.filter(driver=self.a.driver).update(accuracy=1000)
        Availability.objects.exclude(driver=self.a.driver).update(captured_at=timezone.now()-timedelta(hours=1))
        wave = self.release()
        self.assertEqual(wave.state, "review")
        self.assertEqual(wave.exclusions[0], {})  # stale and inaccurate rows never leave SQL
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("admin:drivers_directtask_changelist")), "REVIEW")

    def test_approval_vehicle_and_booking_changes(self):
        wave = self.release()
        Decision.objects.create(pairing=self.a, outcome="suspended", reviewer=self.staff, reason="hold")
        self.assertEqual(self.accept(wave.offers.get()), "revoked")
        VehicleLimits.objects.filter(vehicle=self.b.vehicle).update(usable_km=1)
        self.assertEqual(self.accept(wave.offers.get(outcome="pending")), "revoked")
        self.task.weight = 99
        self.task.save()
        self.assertEqual(self.accept(wave.offers.get(outcome="pending")), "revoked")
        wave.refresh_from_db()
        self.assertEqual(wave.state, "review")

    def test_route_revision_and_unknown_load(self):
        wave = self.release()
        review = wave.review
        review.pk = None
        review.save()
        self.assertEqual(self.accept(wave.offers.get()), "revoked")
        task = booking(self.staff)
        task.weight_known = False
        task.save()
        self.assertEqual(self.release(task).state, "review")

    def test_restricted_road(self):
        VehicleLimits.objects.filter(vehicle=self.a.vehicle).update(kind="e-rickshaw")
        wave = self.release(booking(self.staff, restricted=True))
        self.assertEqual(wave.offers.get().driver, self.b.driver)
        self.assertIn("Trasacco Valley", str(wave.exclusions))

    def test_expired_even_without_processor(self):
        row = self.release().offers.get()
        self.expire()
        self.assertEqual(self.accept(row), "expired")
        self.assertFalse(Assignment.objects.exists())

    @override_settings(DRIVER_MAX_BATCHES=1)
    def test_offline_and_bound(self):
        wave = self.release()
        self.api.post("/driver/availability", {"offline": True}, format="json")
        self.assertEqual(self.accept(wave.offers.get()), "revoked")
        wave.refresh_from_db()
        self.assertEqual(wave.state, "review")

    def test_vehicle_change_invalidates_original_offer(self):
        wave = self.release()
        other = Pairing.objects.create(driver=self.a.driver, vehicle=self.b.vehicle)
        Decision.objects.create(pairing=other, outcome="approved", reviewer=self.staff, reason="Alternate")
        locate(other, 0)
        self.assertFalse(self.api.get("/driver/offers").data["offers"])
        self.assertEqual(self.accept(wave.offers.get()), "revoked")

    def test_manual_workload_and_driver_scope(self):
        assign(self.task.pk, self.staff, self.a.pk, 0, uuid4())
        other = booking(self.staff)
        with self.assertRaises(ValidationError):
            assign(other.pk, self.staff, self.a.pk, 0, uuid4())
        self.assertEqual(self.release(other).offers.get().driver, self.b.driver)
        self.a.driver.kind = "fleet"
        self.a.driver.save()
        self.assertEqual(self.api.get("/driver/offers").status_code, 403)

    def test_small_batch_final_ignore_and_fallback(self):
        self.share()
        Availability.objects.exclude(driver__in=[self.a.driver, self.b.driver]).delete()
        wave = self.release()
        self.assertEqual(self.api.get("/driver/offers").data["offers"][0]["others"], 1)
        for offer in wave.offers.all():
            respond(offer.driver, offer.pk, "ignored", uuid4())
        wave.refresh_from_db()
        self.assertEqual(wave.state, "review")
        self.assertEqual(wave.offers.count(), 2)

    def test_staff_zone_mode_and_availability(self):
        self.client.force_login(self.staff)
        path = reverse("admin:drivers_dispatchmode_add")
        self.assertContains(self.client.get(path), "Greater Accra TEST service")
        response = self.client.post(path, {"zone_name": "Greater Accra TEST service", "shared": "on", "_save": "Save"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.release().shared)
        self.assertContains(self.client.get(reverse("admin:drivers_availability_changelist")), "Fresh")
        response = self.client.get(reverse("admin:drivers_availability_change", args=[Availability.objects.first().pk]))
        self.assertContains(response, "No active job")
        self.assertNotContains(response, "latitude")

    def test_service_area_range_and_tie_break(self):
        locate(self.b, 0)
        self.assertEqual(self.release().offers.get().driver, self.a.driver)
        locate(self.a, 0, 6.61, -1.69)
        locate(self.b, 1)
        VehicleLimits.objects.filter(vehicle=self.b.vehicle).update(usable_km=15)
        wave = self.release(booking(self.staff))
        self.assertNotIn(str(self.a.driver_id), wave.exclusions[0])  # unrelated region
        self.assertIn("approach", str(wave.exclusions))
        self.assertEqual(wave.offers.get().driver, self.pairs[2].driver)

    def test_admin_scoping_release_and_cancel(self):
        other = User.objects.create_user("staff", is_staff=True)
        path = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.client.force_login(other)
        with self.assertRaises(PermissionDenied):
            operate(self.task.pk, other, 0, Decimal("10"))
        for model in ("dispatchmode", "availability"):
            self.assertEqual(self.client.get(reverse(f"admin:drivers_{model}_changelist")).status_code, 403)
        self.client.force_login(self.staff)
        self.assertRedirects(self.client.post(path, {"release": "yes", "fee": "10", "previous": 0}), path)
        wave = OfferRound.objects.get()
        self.assertRedirects(self.client.post(path, {"cancel": wave.pk}), path)
        self.assertEqual(self.accept(wave.offers.get()), "revoked")


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
@override_settings(DRIVER_TEST_ZONES=True)
class OfferRaces(Pilot, TransactionTestCase):
    def race(self, *calls):
        gate = Barrier(len(calls), timeout=10)
        def invoke(call):
            try:
                gate.wait()
                return call()
            except ValidationError:
                return "conflict"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(len(calls)) as executor:
            return list(executor.map(invoke, calls))

    def test_shared(self):
        self.share()
        a, b = self.release().offers.order_by("pk")[:2]
        self.assertCountEqual(self.race(lambda: self.accept(a), lambda: self.accept(b)), ["accepted", "lost"])
        self.assertEqual(Assignment.objects.count(), 1)

    def test_two_jobs(self):
        a, b = self.release().offers.get(), self.release(booking(self.staff)).offers.get()
        self.assertCountEqual(self.race(lambda: self.accept(a), lambda: self.accept(b)), ["accepted", "revoked"])
        self.assertEqual(Assignment.objects.count(), 1)

    def test_manual(self):
        row = self.release().offers.get()
        self.race(lambda: assign(self.task.pk, self.staff, self.b.pk, 0, uuid4()), lambda: self.accept(row))
        self.assertEqual(Assignment.objects.count(), 1)
        row.refresh_from_db()
        self.assertEqual(row.outcome, "accepted" if Assignment.objects.get().pairing == self.a else "revoked")

    def test_two_processors(self):
        wave = self.release()
        self.expire()
        self.race(lambda: process_due(10), lambda: process_due(10))
        self.assertEqual(wave.offers.count(), 2)
        self.assertEqual(wave.offers.get(outcome="pending").driver, self.b.driver)
