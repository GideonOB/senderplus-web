import json
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from packages.models import Package
from .custody import Conflict, record
from .dispatch import assign
from .models import Assignment, RouteReview, Vehicle, Zone
from .routing import active_zones, assess
from .test_dispatch import approved, confirm_origin, dispatcher, User


@override_settings(DRIVER_TEST_ZONES=True)
class RouteTests(TestCase):
    fixtures = ["test_zones.json"]

    def setUp(self):
        self.actor = dispatcher("dispatch")
        self.pair = approved("fleet", self.actor)
        self.vehicle = self.pair.vehicle
        self.limits = self.vehicle.limits
        self.limits.kind = "e-rickshaw"
        self.limits.save()
        self.task = Package.objects.create(sender_address="Original gate", recipient_address="Original hall",
            pickup_gps="GA-123-4567", delivery_instructions="Call on arrival", packed_size="small",
            parcel_count=1, weight=3, weight_known=True)
        self.review = RouteReview.objects.create(task=self.task, reviewer=self.actor,
            pickup_pin=[5.51, -0.19], delivery_pin=[5.51, -0.12], roads_checked=True,
            distance_km=25, load_class="ordinary", notes="Route checked")
        self.url = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.client.force_login(self.actor)

    def assign(self):
        confirm_origin(self.review, self.pair)
        return assign(self.task.pk, self.actor, self.pair.pk, 0, uuid4())

    def test_both_endpoints_and_road(self):
        for field in ("pickup_pin", "delivery_pin"):
            original = getattr(self.review, field)
            setattr(self.review, field, [5.535, -0.165])
            self.review.save()
            with self.assertRaisesMessage(ValidationError, "Trasacco Valley"):
                self.assign()
            setattr(self.review, field, original)
        self.review.waypoints = [[5.51, -0.14], [5.565, -0.135]]
        self.review.save()
        with self.assertRaisesMessage(ValidationError, "East Legon"):
            self.assign()
        self.limits.kind = "van"
        self.limits.save()
        self.assertEqual(self.assign().pairing, self.pair)

    def test_ashanti_restrictions_and_boundary_edges(self):
        self.review.pickup_pin = [6.61, -1.69]
        self.review.delivery_pin = [6.635, -1.665]
        self.assertIn("Hilltop", assess(self.task, self.vehicle, self.review).reason)
        self.review.pickup_pin = [6.61, -1.62]
        self.review.delivery_pin = [6.66, -1.64]
        self.assertIn("Ahenema Kokoben", assess(self.task, self.vehicle, self.review).reason)

    def test_estimate_alone_cannot_clear_a_stop(self):
        self.review.delivery_estimate = self.review.delivery_pin
        self.review.delivery_pin = None
        self.review.save()
        with self.assertRaisesMessage(ValidationError, "confirm both stop pins"):
            self.assign()

    def test_missing_evidence_and_uncertain_load(self):
        self.assertEqual(assess(self.task, self.vehicle, self.review).state, "Eligible")
        self.assertEqual(assess(self.task, Vehicle.objects.create(label="unknown"), self.review).state, "Review")
        for field, value in (("pickup_pin", None), ("roads_checked", False), ("distance_km", None)):
            previous = getattr(self.review, field)
            setattr(self.review, field, value)
            self.assertEqual(assess(self.task, self.vehicle, self.review).state, "Review")
            setattr(self.review, field, previous)
        self.task.weight = None
        self.task.weight_known = False
        self.task.packed_size = "bulky"
        self.task.clarification_required = True
        self.task.save()
        with self.assertRaisesMessage(ValidationError, "establish total weight"):
            self.assign()
        self.review.measured_kg = 4
        self.review.fit_vehicle = self.vehicle
        self.review.save()
        Zone.objects.filter(name="East Legon").update(active=False)
        with self.assertRaisesMessage(ValidationError, "missing Greater Accra"):
            self.assign()

    def test_load_range_and_stale_reassignment(self):
        row = self.assign()
        other = approved("partner", self.actor)
        self.review.distance_km = 110
        self.review.save()
        with self.assertRaisesMessage(ValidationError, "range"):
            assign(self.task.pk, self.actor, other.pk, 1, uuid4(), "Replacement")
        self.assertEqual(Assignment.objects.get(ended_at=None), row)
        self.review.distance_km = 25
        self.review.load_class = "special"
        self.assertEqual(assess(self.task, self.vehicle, self.review).state, "Blocked")
        self.review.load_class = "ordinary"
        self.task.weight = 101
        self.assertEqual(assess(self.task, self.vehicle, self.review).state, "Blocked")
        self.task.weight = 3
        self.task.dimensions = "2m long"
        self.task.handling = "Keep upright"
        self.assertEqual(assess(self.task, self.vehicle, self.review).state, "Review")

    def test_recheck_before_collection(self):
        row = self.assign()
        actor = self.pair.driver.user
        arrival = record(row, actor, action="arrive", version=1, request_id=uuid4(), revision=0)
        api = APIClient()
        api.force_authenticate(actor)
        path = f"/driver/jobs/{row.pk}"
        detail = api.get(path).data
        self.assertIn("collect", detail["actions"])
        self.assertEqual(detail["reviewed_route"], {"id": self.review.pk, "waypoints": []})
        self.limits.capacity_kg = 1
        self.limits.save()
        detail = api.get(path).data
        self.assertNotIn("collect", detail["actions"])
        self.assertTrue(detail["route_review_required"])
        self.assertIsNone(detail["reviewed_route"])
        with self.assertRaises(Conflict):
            record(row, actor, action="collect", version=1, request_id=uuid4(), revision=arrival.pk)
        self.assertEqual(row.events.last().custody, "sender")

    def test_route_is_private_and_corrections_require_a_new_road_check(self):
        self.review.waypoints = [[5.52, -0.18], [5.52, -0.15]]
        self.review.save()
        row = self.assign()
        api = APIClient()
        path = f"/driver/jobs/{row.pk}"
        other = approved("partner", self.actor)
        api.force_authenticate(other.driver.user)
        self.assertEqual(api.get(path).status_code, 404)
        api.force_authenticate(self.pair.driver.user)
        self.assertNotIn("reviewed_route", api.get("/driver/jobs").data[0])
        self.assertEqual(api.get(path).data["reviewed_route"],
                         {"id": self.review.pk, "waypoints": self.review.waypoints})

        form = self.client.get(self.url).context["directions"]
        self.assertFalse(form["roads_checked"].value())
        self.assertEqual(json.loads(form["waypoints"].value()), self.review.waypoints)
        updated = [[5.51, -0.17], [5.52, -0.14]]
        data = dict(directions="Save", previous=self.review.pk, pickup_pin="[5.51,-0.19]",
                    delivery_pin="[5.51,-0.13]", delivery_entrance="Gate B", waypoints=json.dumps(updated),
                    distance_km="25", load_class="ordinary", notes="Confirm new access")
        self.assertRedirects(self.client.post(self.url, data), self.url)
        pending = self.task.route_reviews.last()
        self.assertFalse(pending.roads_checked)
        detail = api.get(path).data
        self.assertTrue(detail["route_review_required"])
        self.assertIsNone(detail["reviewed_route"])
        self.assertEqual(detail["delivery"]["address"], "Original hall")
        self.assertEqual(detail["delivery"]["entrance"], "Gate B")
        data["roads_checked"] = "on"
        self.assertContains(self.client.post(self.url, data), "Directions have changed")
        data["previous"] = pending.pk
        self.assertRedirects(self.client.post(self.url, data), self.url)
        latest = self.task.route_reviews.last()
        self.assertEqual(api.get(path).data["reviewed_route"], {"id": latest.pk, "waypoints": updated})
        self.review.refresh_from_db()
        self.assertTrue(self.review.roads_checked)
        self.assertEqual(self.review.delivery_pin, [5.51, -0.12])
        confirm_origin(latest, other)
        assign(self.task.pk, self.actor, other.pk, row.version, uuid4(), "Shift change")
        self.assertEqual(api.get(path).status_code, 404)

    def test_wrong_address_correction_and_custody_warning(self):
        row = self.assign()
        actor = self.pair.driver.user
        revision = 0
        for action in ("arrive", "collect", "problem"):
            event = record(row, actor, action=action, version=1, request_id=uuid4(), revision=revision,
                           reason="wrong_address" if action == "problem" else "", device_time=timezone.now())
            revision = event.pk
        self.assertContains(self.client.get(self.url), "wrong_address")
        form = dict(directions="Save", previous=self.review.pk, pickup_pin="[5.51,-0.19]",
                    delivery_pin="[5.51,-0.13]", delivery_estimate="[5.535,-0.165]",
                    delivery_entrance="North gate", delivery_landmark="Water tank", waypoints="[]",
                    roads_checked="on", distance_km="25", load_class="ordinary", notes="Confirmed with recipient")
        self.assertRedirects(self.client.post(self.url, form), self.url)
        self.assertEqual(self.task.route_reviews.count(), 2)
        self.assertEqual(self.task.route_reviews.last().reviewer, self.actor)
        api = APIClient()
        api.force_authenticate(actor)
        stop = api.get(f"/driver/jobs/{row.pk}").data["delivery"]
        self.assertEqual(stop["pin"], [5.51, -0.13])
        self.assertEqual(stop["entrance"], "North gate")
        self.assertEqual(stop["landmark"], "Water tank")
        self.assertEqual(stop["address"], "Original hall")
        self.assertEqual(stop["instructions"], "Call on arrival")
        Zone.objects.create(name="Road closed", region="Greater Accra", fixture=True, active=True,
                            restriction="e-rickshaw", source="Test", boundary=[[5.5,-0.2],[5.55,-0.2],[5.5,-0.1]])
        self.assertContains(self.client.get(reverse("admin:drivers_directtask_changelist")), "Road closed")
        detail = api.get(f"/driver/jobs/{row.pk}").data
        self.assertTrue(detail["route_review_required"])
        self.assertIsNone(detail["reviewed_route"])
        self.assertEqual(detail["custody"], "driver")
        self.assertEqual(row.events.last().custody, "driver")

    @override_settings(DRIVER_TEST_ZONES=False)
    def test_zone_authority_verification_and_history(self):
        self.assertFalse(active_zones().exists())
        path = reverse("admin:drivers_zone_add")
        data = dict(name="Service", region="Ashanti", source="Survey fixture", active="on",
                    boundary=json.dumps([[6,-2],[7,-2],[7,-1],[6,-1]]))
        self.assertEqual(self.client.post(path, data).status_code, 403)
        editor = User.objects.create_user("editor", is_staff=True)
        editor.user_permissions.add(*Permission.objects.filter(codename__in=["add_zone", "change_zone", "view_zone"]))
        self.client.force_login(editor)
        self.assertContains(self.client.post(path, data), "verified boundary evidence")
        self.assertEqual(self.client.post(path, data | {"verified": "on"}).status_code, 302)
        zone = active_zones().get()
        change = reverse("admin:drivers_zone_change", args=[zone.pk])
        data.pop("active")
        self.assertEqual(self.client.post(change, data).status_code, 302)
        self.assertEqual(Zone.objects.filter(author=editor).count(), 2)
        self.assertFalse(active_zones().exists())
        self.client.force_login(self.actor)
        self.assertEqual(self.client.post(change, data | {"active": "on"}).status_code, 403)
