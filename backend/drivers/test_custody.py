from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections
from django.http import Http404
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from packages.media_test_support import mocked_storage
from packages.models import Package, PrivateMedia
from packages.private_media import StorageUnavailable
from packages.test_bookings import GIF, post
from packages.test_general_bookings import GENERAL
from .custody import record
from .dispatch import assign
from .models import Assignment, CustodyEvent, Decision
from .test_dispatch import User, approved, dispatcher, reviewed


class CustodyTests(TestCase):
    def setUp(self):
        self.staff = dispatcher("dispatch")
        self.a = approved("fleet", self.staff)
        self.b = approved("partner", self.staff)
        self.owner = User.objects.create_user("buyer")
        self.api = APIClient()
        self.api.force_authenticate(self.owner)
        tracking = post(self.api, uuid4(), GENERAL | {"weight_known": "true", "weight": "2"}).data["tracking_id"]
        self.task = Package.objects.get(tracking_id=tracking)
        reviewed(self.task, self.staff)
        self.path = f"/deliveries/{tracking}"
        self.row = assign(self.task.pk, self.staff, self.a.pk, 0, uuid4())
        self.url = f"/driver/jobs/{self.row.pk}/actions"
        self.api.force_authenticate(self.a.driver.user)

    def payload(self, action, **extra):
        last = self.row.events.last()
        return dict(action=action, request_id=str(uuid4()), device_time=timezone.now().isoformat(),
                    version=1, revision=last.pk if last else 0, **extra)

    def send(self, data, image=None):
        if image:
            data = data | {"photo": SimpleUploadedFile("proof.gif", image, "image/gif")}
        return self.api.post(self.url, data, format="multipart")

    def test_full_delivery_and_recovery(self):
        self.assertEqual(self.send(self.payload("collect")).status_code, 409)
        self.assertEqual(self.send(self.payload("deliver"), GIF).status_code, 409)
        for action in ("arrive", "collect"):
            data = self.payload(action)
            first = self.send(data)
            self.assertEqual(first.status_code, 200, first.data)
            self.assertEqual(self.send(data).data, first.data)
        data = self.payload("deliver")
        self.assertEqual(self.send(data).status_code, 400)
        with mocked_storage() as upload:
            self.assertEqual(self.send(data, b"invalid").status_code, 400)
            upload.side_effect = StorageUnavailable()
            self.assertEqual(self.send(data, GIF).status_code, 503)
            self.task.refresh_from_db()
            self.assertEqual(self.task.status, "in_transit")
            self.assertEqual(self.row.events.last().custody, "driver")
            upload.side_effect = None
            self.assertEqual(self.send(data, GIF).status_code, 200)
            self.assertEqual(self.api.get("/driver/jobs").data, [])
            receipt = self.api.get(f"{self.url}/1/{data['request_id']}")
            self.assertEqual(receipt.data["custody"], "recipient")
            self.assertEqual(self.send(data, GIF).data, receipt.data)
            self.assertEqual(self.send(data, GIF+b"changed").status_code, 409)
            self.assertEqual(upload.call_count, 2)
            self.assertEqual(self.row.events.count(), 3)
            PrivateMedia.objects.filter(state="attached").update(updated_at=timezone.now()-timedelta(days=3))
            output = StringIO()
            call_command("cleanup_private_media", stdout=output)
            self.assertIn("0 eligible", output.getvalue())
            self.assertEqual(self.api.get(self.path+"/proof").status_code, 404)
            self.api.force_authenticate(User.objects.create_user("other"))
            self.assertEqual(self.api.get(self.path+"/proof").status_code, 404)
            self.api.force_authenticate(self.owner)
            self.assertEqual(self.api.get(self.path+"/photo").status_code, 404)
            self.assertIn("url", self.api.get(self.path+"/proof").data)
            self.assertEqual([m["action"] for m in self.api.get(self.path).data["milestones"]],
                             ["arrive", "collect", "deliver"])
            self.assertEqual(set(self.api.get(f"/track/{self.task.tracking_id}").data),
                             {"tracking_id", "status", "status_display", "created_at", "updated_at"})

    def test_exception_and_dispatch(self):
        for action in ("arrive", "collect"):
            self.assertEqual(self.send(self.payload(action)).status_code, 200)
        problem = self.payload("problem", reason="no_answer")
        self.assertEqual(self.send(problem).data["custody"], "driver")
        self.assertEqual(self.send(problem | {"reason": "damage"}).status_code, 409)
        report = self.row.events.last()
        self.assertEqual(self.api.get(f"/driver/jobs/{self.row.pk}").data["actions"], [])
        self.client.force_login(self.staff)
        path = reverse("admin:drivers_directtask_change", args=[self.task.pk])
        self.assertContains(self.client.get(path), "no_answer")
        response = dict(version=1, revision=report.pk, request_id=str(uuid4()), action="retry")
        self.assertEqual(self.client.post(path, response).status_code, 302)
        self.assertEqual(self.row.events.last().actor, self.staff)
        self.assertEqual(self.row.events.last().custody, "driver")
        self.assertIn("deliver", self.api.get(f"/driver/jobs/{self.row.pk}").data["actions"])

    def test_stale_role_pairing_and_legacy_denial(self):
        self.api.force_authenticate(self.staff)
        self.assertEqual(self.api.post(f"/advance-status/{self.task.tracking_id}").status_code, 409)
        self.staff.user_permissions.add(Permission.objects.get(codename="view_package"))
        self.client.force_login(self.staff)
        self.client.post(reverse("admin:packages_package_changelist"), {
            "action": "advance_status_action", "_selected_action": self.task.pk,
        })
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "booking_received")
        self.api.force_authenticate(self.a.driver.user)
        payload = self.payload("arrive")
        self.assertEqual(self.send(payload | {"version": 2}).status_code, 409)
        assign(self.task.pk, self.staff, self.b.pk, 1, uuid4(), "Shift")
        self.assertEqual(self.send(payload).status_code, 404)
        self.assertEqual(self.api.get(self.path+"/proof").status_code, 404)
        self.api.force_authenticate(self.b.driver.user)
        self.row = Assignment.objects.get(version=2)
        self.url = f"/driver/jobs/{self.row.pk}/actions"
        Decision.objects.create(pairing=self.b, reviewer=self.staff, outcome="suspended", reason="test")
        self.assertEqual(self.send(payload | {"version": 2}).status_code, 404)
        self.assertFalse(CustodyEvent.objects.exists())

    def test_legacy_services(self):
        for service, initial, collected, terminal in [
            ("bus_to_campus", "waiting_bus", "en_route_campus", "delivered"),
            ("doorstep", "awaiting_pickup", "out_for_delivery", "doorstep_delivered"),
        ]:
            package = Package.objects.create(service=service, status=initial, booked_by=self.owner,
                                             weight_known=True, weight=2, packed_size="small", parcel_count=1)
            reviewed(package, self.staff)
            self.row = assign(package.pk, self.staff, self.a.pk, 0, uuid4())
            self.url = f"/driver/jobs/{self.row.pk}/actions"
            self.assertEqual(self.send(self.payload("arrive")).data["status"], initial)
            self.assertEqual(self.send(self.payload("collect")).data["status"], collected)
            with mocked_storage():
                self.assertEqual(self.send(self.payload("deliver"), GIF).data["status"], terminal)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
class CollectionRace(TransactionTestCase):
    def test_collection_or_reassignment(self):
        staff = dispatcher("dispatch")
        a, b = approved("fleet", staff), approved("partner", staff)
        task = Package.objects.create(weight=2, weight_known=True, packed_size="small", parcel_count=1)
        reviewed(task, staff)
        row = assign(task.pk, staff, a.pk, 0, uuid4())
        arrival = record(row, a.driver.user, action="arrive", revision=0, version=1, request_id=uuid4())
        barrier = Barrier(2)

        def compete(collect):
            try:
                barrier.wait(timeout=10)
                if collect:
                    record(row, a.driver.user, action="collect", revision=arrival.pk, version=1, request_id=uuid4())
                else:
                    assign(task.pk, staff, b.pk, 1, uuid4(), "Shift")
                return True
            except (ValidationError, Http404):
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            collected, replaced = pool.map(compete, [True, False])
        self.assertNotEqual(collected, replaced)
        task.refresh_from_db()
        self.assertEqual(Assignment.objects.get(ended_at=None).pairing, a if collected else b)
        self.assertEqual(task.status, "en_route_campus" if collected else "waiting_bus")
        self.assertEqual(row.events.filter(action="collect").exists(), collected)
