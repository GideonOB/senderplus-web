from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Package

User = get_user_model()
PAYLOAD = {
    "service": "doorstep", "booking_role": "sender",
    "sender_name": "Ama", "sender_phone": "024 123 4567", "sender_address": "Shop 123",
    "recipient_name": "Kofi", "recipient_phone": "+233 (55) 123-4567", "recipient_address": "House 46",
    "pickup_area": "Test area", "delivery_area": "Test area",
    "package_name": "Books", "package_type": "documents", "packed_size": "small", "parcel_count": "2",
    "weight_known": "false", "value": "0",
}
GIF = b64decode("R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==")


def post(client, key, payload):
    return client.post("/submit-package", payload, format="multipart", HTTP_IDEMPOTENCY_KEY=str(key))


class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("customer")
        cls.other = User.objects.create_user("other")
        cls.staff = User.objects.create_superuser("staff", "staff@example.com", "test-only")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_each_service_and_role_keeps_booking_owner_and_actual_addresses(self):
        for role in Package.BookingRole.values:
            for service in Package.Service.values:
                campus = {"campus": "Test campus", "hall": "Test hall", "transport_operator": "Test bus"} if service == "bus_to_campus" else {}
                with self.subTest(role=role, service=service):
                    result = post(self.client, uuid4(), PAYLOAD | campus | {
                        "service": service, "booking_role": role, "booked_by": self.other.pk,
                    })
                    self.assertEqual(result.status_code, 200, result.data)
                    package = Package.objects.get(tracking_id=result.data["tracking_id"])
                    self.assertEqual(package.status, "waiting_bus" if campus else "awaiting_pickup")
                    self.assertEqual(package.booked_by, self.owner)
                    self.assertEqual(package.booking_role, role)
                    self.assertEqual(package.sender_address, PAYLOAD["sender_address"])
                    self.assertEqual(package.sender_phone, "+233241234567")
                    self.assertEqual(package.recipient_phone, "+233551234567")
                    self.assertFalse(package.weight_known)
                    self.assertIsNone(package.weight)
                    self.assertEqual(package.value, 0)
                    self.assertEqual(package.parcel_count, 2)
                    self.assertTrue(package.clarification_required)

    @override_settings(BOOKING_SUPPORTED_AREAS={"test area"})
    def test_validates_value_weight_contacts_role_and_coverage(self):
        cases = [
            ("value", None), ("value", "-1"), ("value", "invalid"),
            ("parcel_count", "0"), ("parcel_count", "1.5"),
            ("weight", "2"), ("weight_known", "unknown"), ("sender_phone", "+442079460000"),
            ("recipient_phone", "02412345678"), ("booking_role", "admin"), ("pickup_area", "Out of area"),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                fields = PAYLOAD | {field: value}
                if value is None:
                    fields.pop(field)
                response = post(self.client, uuid4(), fields)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data)
        for extra, field in [
            ({"weight_known": "true"}, "weight"),
            ({"weight_known": "true", "weight": "0"}, "weight"),
            ({"service": "bus_to_campus"}, "campus"),
            ({"campus": "Test campus"}, "campus"),
            ({"package_type": "other"}, "description"),
        ]:
            response = post(self.client, uuid4(), PAYLOAD | extra)
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn(field, response.data)
        response = post(self.client, uuid4(), PAYLOAD | {"weight_known": "true", "weight": "1.25"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Package.objects.get().clarification_required)

    def test_replay_conflict_photo_and_receipt_isolation(self):
        key = uuid4()
        with TemporaryDirectory() as local_media, override_settings(MEDIA_ROOT=local_media):
            def photo(content):
                return {"photo": SimpleUploadedFile("parcel.gif", content, content_type="image/gif")}

            first = post(self.client, key, PAYLOAD | photo(GIF))
            again = post(self.client, key, PAYLOAD | photo(GIF))
            edited = post(self.client, key, PAYLOAD | {"value": "50"} | photo(GIF))
            replaced = post(self.client, key, PAYLOAD | photo(GIF + b"changed"))
            self.assertEqual(first.status_code, 200, first.data)
            self.assertEqual(again.data, first.data)
            self.assertEqual(edited.status_code, 409, edited.data)
            self.assertEqual(replaced.status_code, 409, replaced.data)
            self.assertEqual(Package.objects.count(), 1)
            self.assertEqual(len(Package._meta.get_field("photo").storage.listdir("package_photos")[1]), 1)
            receipt = self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(key))
            self.assertEqual(receipt.data, first.data)
            self.client.force_authenticate(self.other)
            self.assertEqual(self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(key)).status_code, 404)
            self.assertEqual(self.client.get(f'/deliveries/{first.data["tracking_id"]}').status_code, 404)
            self.assertEqual(post(self.client, key, PAYLOAD).status_code, 200)
            self.client.force_authenticate(None)
            self.assertEqual(post(self.client, key, PAYLOAD).status_code, 401)
            self.assertEqual(self.client.post("/submit-package", PAYLOAD).status_code, 401)

    def test_doorstep_status_privacy_and_staff_clarification(self):
        result = post(self.client, uuid4(), PAYLOAD | {"packed_size": "bulky", "weight_known": "true", "weight": "3"})
        tracking = result.data["tracking_id"]
        package = Package.objects.get(tracking_id=tracking)
        self.assertTrue(package.clarification_required)
        status_url = f"/advance-status/{tracking}"
        self.assertEqual(self.client.post(status_url).status_code, 403)
        self.client.force_authenticate(self.staff)
        for phase in ("out_for_delivery", "doorstep_delivered"):
            self.assertEqual(self.client.post(status_url).data["status"], phase)
        self.assertEqual(self.client.post(status_url).status_code, 409)
        self.client.force_authenticate(None)
        self.assertEqual(set(self.client.get(f"/track/{tracking}").data), {
            "tracking_id", "status", "status_display", "created_at", "updated_at",
        })
        self.client.force_login(self.staff)
        change = self.client.get(reverse("admin:packages_package_change", args=[package.pk]))
        self.assertContains(change, 'name="clarification_notes"')
        self.assertContains(change, 'name="clarification_required"')
        self.assertNotContains(change, 'name="status"')


@skipUnless(connection.vendor == "postgresql", "Row-lock concurrency is verified on PostgreSQL")
class ConcurrentBookingTests(TransactionTestCase):
    def test_two_connections_create_one_booking_and_one_photo(self):
        owner = User.objects.create_user("concurrent")
        key = uuid4()
        ready = Barrier(2)

        def send():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(owner)
                ready.wait(timeout=10)
                photo = SimpleUploadedFile("parcel.gif", GIF, content_type="image/gif")
                response = post(client, key, PAYLOAD | {"photo": photo})
                return response.status_code, response.data
            finally:
                connections.close_all()

        with TemporaryDirectory() as local_media, override_settings(MEDIA_ROOT=local_media):
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: send(), range(2)))
            self.assertEqual(results[0][0], 200, results)
            self.assertEqual(results[0], results[1])
            self.assertEqual(Package.objects.count(), 1)
            self.assertEqual(len(Package._meta.get_field("photo").storage.listdir("package_photos")[1]), 1)
