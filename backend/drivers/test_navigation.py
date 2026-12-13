from datetime import timedelta
from uuid import uuid4

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .approach import current_approach, zone_key
from .corridor import locate
from .dispatch import assign
from .models import ApproachReview, Availability, NavigationFix, Zone
from .routing import active_zones
from .test_offers import Pilot


class CorridorTests(SimpleTestCase):
    def test_wait_drift_and_backward_movement(self):
        points = [[5.6, -.19], [5.54, -.19]]
        for x in (5.5955, 5.5956, 5.5954):
            result = locate(points, [x, -.18992], 9, 500, 6)
            self.assertEqual(result.state, "on_route")
            self.assertGreaterEqual(result.metres, 500)
            self.assertAlmostEqual(result.offset, 9, delta=1)
        self.assertEqual(locate(points, [5.55, -.19], 12, 0, 2).state, "review")
        self.assertEqual(locate(points, [5.55, -.1896], 12, 0, 200).state, "refresh")
        self.assertEqual(locate(points, [5.55, -.17], 12, 0, 200).state, "deviation")

    def test_parallel_and_crossing_cannot_skip_forward(self):
        parallel = [[5.51,-.19], [5.55,-.19], [5.55,-.18985], [5.51,-.18985]]
        self.assertEqual(locate(parallel, [5.52,-.18992], 12, 0, 400).state, "review")
        early = locate(parallel, [5.52,-.18992], 12, 0, 40)
        self.assertEqual(early.segment, 0)
        self.assertEqual(len(early.remaining), 2)
        loop = [[5.51,-.19], [5.53,-.17], [5.53,-.19], [5.51,-.17]]
        self.assertEqual(locate(loop, [5.52,-.18], 8, 0, 400).state, "review")
        self.assertEqual(locate(loop, [5.52,-.18], 8, 0, 50).segment, 0)

    def test_missed_turn_and_sparse_geometry(self):
        turn = [[5.51,-.19], [5.55,-.19], [5.55,-.15]]
        self.assertEqual(locate(turn, [5.55,-.17], 8, 0, 300).state, "review")
        reached = locate(turn, turn[1], 8, 0, 150)
        self.assertEqual(locate(turn, [5.55,-.17], 8, reached.metres, 100).state, "on_route")
        self.assertEqual(locate([[5.51,-.19],[5.64,-.19]], [5.52,-.19], 8, 0, 60).state, "review")


@override_settings(DRIVER_TEST_ZONES=True)
class NavigationTests(Pilot, TestCase):
    def setUp(self):
        super().setUp()
        self.review = self.task.route_reviews.get()
        self.fix = self.a.driver.availability
        self.fix.latitude = 5.57
        self.fix.save()
        self.points = [[5.56,-.19], [5.55,-.19], [5.54,-.19], [5.53,-.19], [5.52,-.19]]
        self.evidence = ApproachReview.objects.create(review=self.review, pairing=self.a, reviewer=self.staff,
            origin=[5.57,-.19], pickup=self.review.pickup_pin, waypoints=self.points, accuracy=12,
            distance_km=8, source="Fictional", reason="Test", vehicle_kind="van",
            zone_key=zone_key(active_zones(), "van"), session=self.fix.session)

    def start(self):
        self.row = assign(self.task.pk, self.staff, self.a.pk, 0, uuid4())
        self.nav = self.row.navigation.get()
        self.nav.confirmed_at = timezone.now()-timedelta(minutes=5)
        self.nav.save()
        self.path = f"/driver/jobs/{self.row.pk}"

    def move(self, lat, lon=-.19, accuracy=8):
        return self.api.post(self.path+"/location", dict(latitude=lat, longitude=lon, accuracy=accuracy,
            captured_at=timezone.now().isoformat()), format="json")

    def test_progress_offline_expiry_and_reopen(self):
        self.start()
        self.fix.latitude = 5.5655
        self.fix.save()
        self.assertIn("moved", current_approach(self.review, self.a).reason)
        self.assertEqual(self.api.get(self.path).data["approach_status"], "on_route")
        self.api.post("/driver/availability", {"offline": True}, format="json")
        ApproachReview.objects.update(recorded_at=timezone.now()-timedelta(minutes=20))
        self.assertEqual(self.move(5.525).data["approach_status"], "on_route")
        result = self.api.get(self.path).data["reviewed_approach"]
        self.assertEqual(result["origin"], [5.525,-.19])
        self.assertEqual(result["waypoints"], self.points[-1:])
        self.assertFalse(Availability.objects.filter(driver=self.a.driver).exists())
        self.assertEqual(NavigationFix.objects.count(), 1)
        self.row.navigation.update(confirmed_at=timezone.now()-timedelta(minutes=2))
        self.assertEqual(self.move(5.5104).data["approach_status"], "approaching")
        self.assertEqual(self.api.get(self.path).data["reviewed_approach"]["waypoints"], [])
        self.row.navigation.update(approved_at=timezone.now()-timedelta(hours=3))
        self.assertEqual(self.api.get(self.path).data["approach_status"], "review")

    def test_fleet_refresh_and_reassignment(self):
        self.a.driver.kind = "fleet"
        self.a.driver.save()
        self.evidence.session = None
        self.evidence.save()
        Availability.objects.filter(driver=self.a.driver).delete()
        self.start()
        NavigationFix.objects.update(captured_at=timezone.now()-timedelta(minutes=6))
        self.assertEqual(self.api.get(self.path).data["approach_status"], "refresh")
        self.assertEqual(self.move(5.5655).data["approach_status"], "on_route")
        self.assertEqual(self.move(5.565, -.18).data["approach_status"], "deviation")
        detail = self.api.get(self.path).data
        self.assertIn("problem", detail["actions"])
        self.assertEqual(detail["custody"], "sender")
        assign(self.task.pk, self.staff, self.b.pk, 1, uuid4(), "Change")
        self.assertEqual(self.move(5.565).status_code, 404)
        self.assertEqual(self.api.get(self.path).status_code, 404)
        self.assertFalse(NavigationFix.objects.filter(assignment=self.row).exists())

    def test_restricted_point_and_uncertainty_override_corridor(self):
        Zone.objects.create(name="Test road", region="Greater Accra", restriction="van",
            fixture=True, active=True, source="Fixture", boundary=[[5.56,-.1898],[5.57,-.1898],[5.57,-.18],[5.56,-.18]])
        self.evidence.zone_key = zone_key(active_zones(), "van")
        self.evidence.save()
        self.start()
        self.assertEqual(self.move(5.565, -.18975).data["approach_status"], "restricted")
        self.assertEqual(self.move(5.565, -.18985).data["approach_status"], "refresh")
        self.assertIsNone(self.api.get(self.path).data["reviewed_approach"])

    def test_zone_change_and_withdrawal(self):
        self.start()
        url = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.client.force_login(self.staff)
        self.client.post(url, {"withdraw":self.nav.pk, "reason":"Closure"})
        self.nav.refresh_from_db()
        self.assertEqual(self.nav.withdrawn_by, self.staff)
        self.assertEqual(self.api.get(self.path).data["approach_status"], "review")

    def test_new_zone_revision(self):
        self.start()
        zone = Zone.objects.get(name="Greater Accra TEST service")
        zone.pk = None
        zone.save()
        self.assertEqual(self.api.get(self.path).data["approach_status"], "review")

    def test_changed_pickup(self):
        self.start()
        self.review.pickup_pin = [5.513,-.19]
        self.review.save()
        self.assertEqual(self.api.get(self.path).data["approach_status"], "review")
