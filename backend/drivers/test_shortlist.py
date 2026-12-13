from datetime import timedelta
from math import degrees
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.utils import timezone

from .eligibility import eligible_pairings
from .management.commands.offer_demo import booking, create_partner, locate
from .matching import Match, commitments
from .models import Assignment, Availability, Offer, OfferRound, VehicleLimits
from .route_provider import RoadRoute
from .routing import kilometres
from .test_offers import Pilot


@override_settings(DRIVER_TEST_ZONES=True)
class ShortlistTests(Pilot, TestCase):
    def setUp(self):
        super().setUp()
        self.wave = OfferRound.objects.create(task=self.task, dispatcher=self.staff,
            review=self.task.route_reviews.get(), zone_name="test", shared=True, fee=40, earnings=26,
            percent=65, fingerprint="test")

    def rank(self, limit=5):
        return [f.driver_id for f in Match(self.task).ranked(self.wave, limit)]

    def reference(self, limit):
        # Exhaustive scan with the canonical permissions independent of the SQL shortlist.
        match = Match(self.task)
        previous = set(self.wave.offers.values_list("driver_id", flat=True))
        approved = set(eligible_pairings().values_list("pk", flat=True))
        busy = set(commitments().values_list("pairing__driver_id", flat=True))
        eligible = []
        for f in Availability.objects.select_related("driver", "pairing__driver", "pairing__vehicle__limits"):
            f.approved, f.busy = f.pairing_id in approved, f.driver_id in busy
            if f.driver_id not in previous and not match.exclusion(f):
                eligible.append(f)
        time = all(f.minutes is not None for f in eligible)
        eligible.sort(key=lambda f: (f.minutes if time else f.distance, f.distance, f.driver_id))
        return [f.driver_id for f in eligible[:limit]]

    @override_settings(DRIVER_MATCH_BATCH=2)
    def test_must_continue_after_rejections_and_ignore(self):
        VehicleLimits.objects.filter(vehicle=self.a.vehicle).update(kind="e-rickshaw")
        VehicleLimits.objects.filter(vehicle=self.b.vehicle).update(usable_km=1)
        pair = self.pairs[2]
        Offer.objects.create(round=self.wave, driver=pair.driver, pairing=pair, session=uuid4(), batch=1,
                             recipients=1, deadline=timezone.now(), outcome="ignored")
        busy = self.pairs[3]
        Assignment.objects.create(pairing=busy, dispatcher=self.staff, task=booking(self.staff), request_id=uuid4(), version=1)
        for k in (1, 5):
            self.assertEqual(self.rank(k), self.reference(k))
        self.assertEqual(self.rank(), [p.driver_id for p in self.pairs[4:]])

    @override_settings(DRIVER_MATCH_BATCH=2)
    def test_travel_time_across_batches_and_fallback(self):
        def estimate(start, end, kind):
            minutes = 40 - round((start[0]-5.51)*1000)
            return RoadRoute([start, end], 8, minutes, "fixture", timezone.now(), True)
        with patch("drivers.route_provider.estimate", estimate):
            self.assertEqual(self.rank(), self.reference(5))
            self.assertEqual(self.rank(1), [self.pairs[-1].driver_id])
        with patch("drivers.route_provider.estimate", lambda a,b,k: estimate(a,b,k) if a[0] < 5.534 else None):
            self.assertEqual(self.rank(), self.reference(5))
            self.assertEqual(self.rank(1), [self.a.driver_id])

    def test_box_and_exact_radius(self):
        delta = degrees(15 / 6371)
        locate(self.a, 0, 5.51 + delta - .000001, -.19)
        locate(self.b, 0, 5.51 + delta + .000001, -.19)
        corner = self.pairs[2]
        locate(corner, 0, 5.63, -.07)
        east = self.pairs[3]
        locate(east, 0, 5.51, -.19 + delta*1.003)
        self.assertLess(kilometres([5.51,-.19], [5.51, -.19 + delta*1.003]), 15)
        result = self.rank()
        self.assertEqual(result, self.reference(5))
        self.assertIn(self.a.driver_id, result)
        self.assertIn(east.driver_id, result)
        self.assertNotIn(self.b.driver_id, result)
        self.assertNotIn(corner.driver_id, result)

    def test_inactive_inaccurate_stale_and_role(self):
        self.a.driver.user.senderplus_roles.all().delete()
        self.b.driver.user.is_active = False
        self.b.driver.user.save()
        Availability.objects.filter(driver=self.pairs[2].driver).update(accuracy=99)
        Availability.objects.filter(driver=self.pairs[3].driver).update(received_at=timezone.now()-timedelta(minutes=6))
        self.pairs[4].driver.kind = "fleet"
        self.pairs[4].driver.save()
        self.assertEqual(self.rank(), self.reference(5))
        self.assertEqual(list(Match(self.task).pool(self.wave).values_list("driver_id", flat=True)),
                         [self.pairs[5].driver_id])

    def test_bounded_queries_and_audit(self):
        for i in range(32):
            pair = create_partner(self.staff, f"driver{i}")
            locate(pair, 0, 6.61, -1.69)
        match = Match(self.task)
        with self.assertNumQueries(2):
            self.assertEqual(len(match.ranked(self.wave, 5)), 5)
        self.assertEqual(match.retrieved, 6)
        self.assertEqual(self.rank(), self.reference(5))
        Availability.objects.update(latitude=5.51, longitude=-.19)
        VehicleLimits.objects.update(capacity_kg=1)
        match = Match(self.task)
        with self.assertNumQueries(2):
            self.assertFalse(match.ranked(self.wave, 5))
        self.assertEqual(len(self.wave.exclusions[-1]), 20)
