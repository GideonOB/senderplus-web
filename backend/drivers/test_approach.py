import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .approach import current_approach, zone_key
from .dispatch import assign
from .models import ApproachReview, Availability, VehicleLimits, Zone
from .offers import process_due
from .route_provider import RoadRoute
from .routing import active_zones
from .test_dispatch import User
from .test_offers import Pilot


@override_settings(DRIVER_TEST_ZONES=True)
class ApproachTests(Pilot, TestCase):
    def setUp(self):
        super().setUp()
        # Leave room in the five-person batch for the more distant detour.
        Availability.objects.filter(driver=self.pairs[-1].driver).delete()
        self.review = self.task.route_reviews.get()
        self.origin = [5.55, -.15]
        self.detour = [[5.55, -.18], [5.55, -.19]]
        self.fix = Availability.objects.get(driver=self.a.driver)
        self.move(self.origin)
        self.a.vehicle.limits.kind = "e-rickshaw"
        self.a.vehicle.limits.save()
        self.url = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.client.force_login(self.staff)

    def move(self, point):
        self.fix.latitude, self.fix.longitude = point
        self.fix.save()

    def decision(self):
        return current_approach(self.review, self.a)

    def verify(self, **changes):
        data = dict(approach="Save", verified="on", pairing=self.a.pk, origin=json.dumps(self.origin),
                    accuracy=12, waypoints=json.dumps(self.detour), distance_km=10, source="Fictional survey",
                    reason="Use west detour", review_id=self.review.pk, configuration=zone_key(active_zones(), None))
        return self.client.post(self.url, data | changes)

    def test_inside_uncertain_and_unsupported_origin(self):
        self.move([5.535, -.165])
        self.assertEqual(self.decision().state, "Blocked")
        self.assertIn("Trasacco", str(self.release().exclusions))
        with self.assertRaisesMessage(ValidationError, "Driver inside"):
            assign(self.task.pk, self.staff, self.a.pk, 0, uuid4())
        self.move([5.535, -.17005])  # roughly 5.5 m outside, uncertainty 12 m
        self.assertIn("GPS uncertainty", self.decision().reason)
        self.move([5.535, -.171])
        self.assertNotIn("GPS uncertainty", self.decision().reason)
        self.move([5.4, -.19])
        self.assertIn("Outside", self.decision().reason)

    def test_line_is_not_road_evidence_and_staff_cannot_override(self):
        self.assertEqual(self.decision().state, "Review")
        self.assertIn("Straight-line", self.decision().reason)
        self.assertContains(self.verify(waypoints="[]"), "Restricted road on approach")
        self.assertFalse(ApproachReview.objects.exists())
        self.move([5.52, -.19])
        self.assertIn("requires route verification", self.decision().reason)
        self.client.force_login(User.objects.create_user("other", is_staff=True))
        self.assertEqual(self.verify().status_code, 403)

    def test_verified_detour_and_private_handoff(self):
        self.assertRedirects(self.verify(), self.url)
        saved = ApproachReview.objects.get()
        self.assertEqual(saved.reviewer, self.staff)
        self.assertEqual(saved.session, self.fix.session)
        self.assertEqual(self.decision().state, "Eligible")
        self.share()
        row = self.release().offers.get(driver=self.a.driver)
        preview = self.api.get("/driver/offers").content
        for private in (b"origin", b"waypoints", b"5.55", b"pickup_pin", b"survey"):
            self.assertNotIn(private, preview)
        self.assertEqual(self.accept(row), "accepted")
        row.refresh_from_db()
        path = f"/driver/jobs/{row.assignment_id}"
        data = self.api.get(path).data
        self.assertEqual(data["reviewed_approach"]["waypoints"], self.detour)
        self.assertEqual(data["reviewed_route"]["waypoints"], [])
        self.move([5.535, -.165])
        data = self.api.get(path).data
        self.assertIsNone(data["reviewed_approach"])
        self.assertTrue(data["approach_review_required"])
        self.assertEqual(data["pickup"]["address"], self.task.sender_address)
        self.api.force_authenticate(self.b.driver.user)
        self.assertEqual(self.api.get(path).status_code, 404)

    def test_movement_and_worker_sweep(self):
        self.verify()
        self.share()
        wave = self.release()
        offer = wave.offers.get(driver=self.a.driver)
        self.move([5.552, -.15])
        self.assertFalse(self.api.get("/driver/offers").data["offers"])
        wave.next_check = timezone.now()
        wave.save()
        process_due(10)
        offer.refresh_from_db()
        self.assertEqual(offer.outcome, "revoked")
        self.assertIn("moved", offer.reason)
        self.assertEqual(self.accept(offer), "revoked")

    def test_acceptance_uses_latest_origin(self):
        self.verify()
        self.share()
        offer = self.release().offers.get(driver=self.a.driver)
        self.move([5.535, -.165])
        self.assertEqual(self.accept(offer), "revoked")
        self.assertFalse(self.task.assignments.exists())

    def test_stale_fix_review_expiry_and_new_zone_revision(self):
        self.verify()
        Availability.objects.filter(pk=self.fix.pk).update(captured_at=timezone.now()-timedelta(hours=1))
        self.assertIn("stale", self.decision().reason)
        self.move(self.origin)
        ApproachReview.objects.update(recorded_at=timezone.now()-timedelta(hours=1))
        self.assertIn("expired", self.decision().reason)
        self.verify()
        zone = Zone.objects.get(name="Trasacco Valley")
        zone.pk = None
        zone.save()
        self.assertIn("changed", self.decision().reason)
        self.review.pk = None
        self.review.save()
        self.assertIn("Straight-line", self.decision().reason)

    @patch("drivers.route_provider.estimate")
    def test_provider_checks_all_segments_and_combined_range(self, provider):
        def road(via, distance, verified=True):
            provider.return_value = RoadRoute([self.origin, *via, self.review.pickup_pin],
                distance, 8, "Test provider", timezone.now(), verified)
            return self.decision()
        self.assertEqual(road(self.detour, 10).state, "Eligible")
        self.assertEqual(road([[5.535, -.165]], 10).state, "Blocked")
        self.assertEqual(road(self.detour, 10, False).state, "Review")
        self.assertEqual(road(self.detour, 66).state, "Blocked")
        self.assertEqual(road(self.detour, 64).state, "Review")
        self.assertEqual(road(self.detour, 1).state, "Review")

    def test_unrestricted_fallback_and_reserve(self):
        VehicleLimits.objects.filter(vehicle=self.a.vehicle).update(kind="van", usable_km=24)
        self.a.vehicle.limits.refresh_from_db()
        self.assertEqual(self.decision().state, "Review")
        with override_settings(DRIVER_APPROACH_FACTOR=1, DRIVER_RANGE_RESERVE_KM=1):
            self.assertEqual(self.decision().state, "Eligible")

    def test_fleet_origin_only_requires_unrestricted_vehicle(self):
        self.a.driver.kind = "fleet"
        self.a.driver.save()
        Availability.objects.filter(driver=self.a.driver).delete()
        self.assertContains(self.verify(distance_km="", waypoints="[]"), "Verify a detour")
        VehicleLimits.objects.filter(vehicle=self.a.vehicle).update(kind="van")
        self.assertRedirects(self.verify(distance_km="", waypoints="[]"), self.url)
        row = assign(self.task.pk, self.staff, self.a.pk, 0, uuid4())
        self.assertEqual(row.pairing, self.a)
