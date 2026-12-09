from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from accounts.models import CustomerProfile, UserRole
from .media_test_support import mocked_storage
from .models import BookingEmail, BusinessProfile, GENERAL_STATUS_ORDER, Package
from .test_bookings import GIF, PAYLOAD, post


GENERAL = {field: value for field, value in PAYLOAD.items() if field not in ("service", "package_type")}
GENERAL.update(purpose="personal", package_name="Three textbooks", value="125.50")
SHOP = {"purpose": "business", "business_party": "sender", "sender_business_name": "Ama’s online shop"}


class GeneralBookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", email="owner@example.com")
        CustomerProfile.objects.create(user=cls.owner, email_verified=True, phone_number="+442079460123")
        cls.other = users.create_user("other")
        cls.staff = users.create_superuser("staff", "staff@example.com", "test-only")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def profile(self, name="Same trading name", key=None):
        return self.client.post("/business-profiles", {"name": name, "town": "Accra"}, format="json",
                                HTTP_IDEMPOTENCY_KEY=str(key or uuid4()))

    def test_roles_and_classification_are_independent(self):
        for role in Package.BookingRole.values:
            for party in (None, *Package.BusinessParty.values):
                with self.subTest(role=role, party=party):
                    data = GENERAL | {"booking_role": role}
                    if party:
                        data.update(purpose="business", business_party=party)
                        for side in ("sender", "recipient"):
                            if party in (side, "both"):
                                data[f"{side}_business_name"] = f"{side} shop"
                    result = post(self.client, uuid4(), data)
                    self.assertEqual(result.status_code, 200, result.data)
                    package = Package.objects.get(tracking_id=result.data["tracking_id"])
                    self.assertEqual((package.service, package.status), ("general", "booking_received"))
                    self.assertEqual((package.booking_role, package.purpose, package.business_party), (role, data["purpose"], party))
                    self.assertEqual(package.booked_by, self.owner)
                    self.assertEqual(package.sender_phone, "+233241234567")
                    self.assertEqual(package.recipient_phone, "+233551234567")
                    self.assertTrue(package.clarification_required)
                    self.assertIsNone(package.weight)
                    for side in ("sender", "recipient"):
                        self.assertEqual(getattr(package, f"{side}_business_name"), data.get(f"{side}_business_name"))
        self.assertFalse(BusinessProfile.objects.exists())

    def test_missing_or_inactive_fields_fail_and_no_partial_effects(self):
        cases = [
            ({"purpose": ""}, "purpose"), ({"purpose": "business"}, "business_party"),
            ({"purpose": "business", "business_party": "sender"}, "sender_business_name"),
            ({"purpose": "business", "business_party": "recipient"}, "recipient_business_name"),
            (SHOP | {"business_party": "both"}, "recipient_business_name"),
            ({"business_party": "sender"}, "business_party"), ({"sender_business_name": "Hidden"}, "sender_business_name"),
            ({"save_sender_business": "true"}, "save_sender_business"),
            (SHOP | {"recipient_business_profile": str(uuid4())}, "recipient_business_profile"),
            ({"campus": "Hall"}, "campus"), ({"service": "doorstep"}, "service"),
            ({"parcel_count": "0"}, "parcel_count"), ({"value": ""}, "value"),
            ({"weight_known": "true", "weight": "0"}, "weight"), ({"weight": "1"}, "weight"),
            ({"recipient_phone": "+442079460123"}, "recipient_phone"),
        ]
        for changes, field in cases:
            with self.subTest(field=field, changes=changes):
                result = post(self.client, uuid4(), GENERAL | changes)
                self.assertEqual(result.status_code, 400, result.data)
                self.assertIn(field, result.data)
        # Creating the first side must also roll back when the second reference cannot be used.
        invalid = SHOP | {"business_party": "both", "save_sender_business": "true", "recipient_business_name": "Shop",
                          "recipient_business_profile": str(uuid4())}
        self.assertEqual(post(self.client, uuid4(), GENERAL | invalid).status_code, 400)
        self.assertFalse(Package.objects.exists())
        self.assertFalse(BusinessProfile.objects.exists())

    def test_business_opt_in_is_atomic_replayable_and_names_do_not_merge(self):
        key = uuid4()
        data = GENERAL | SHOP | {"business_party": "both", "save_sender_business": "true",
                                 "recipient_business_name": SHOP["sender_business_name"]}
        first = post(self.client, key, data)
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(post(self.client, key, data).data, first.data)
        self.assertEqual(self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(key)).data, first.data)
        package = Package.objects.get()
        business = BusinessProfile.objects.get()
        self.assertEqual((business.owner, business.address, business.town), (self.owner, package.sender_address, package.pickup_area))
        self.assertEqual(package.sender_business_profile, business)
        self.assertIsNone(package.recipient_business_profile)
        for changes in ({"save_sender_business": "false"}, {"sender_business_name": "Another name"},
                        {"business_party": "sender"}, {"purpose": "personal"}, {"sender_business_profile": str(uuid4())}):
            self.assertEqual(post(self.client, key, data | changes).status_code, 409)
        self.assertEqual(BookingEmail.objects.count(), 1)
        self.assertEqual(self.profile(business.name).status_code, 201)
        self.assertEqual(BusinessProfile.objects.count(), 2)
        self.assertFalse(UserRole.objects.filter(user=self.owner).exclude(role=UserRole.Role.CUSTOMER).exists())

    def test_profile_crud_owner_checks_and_immutable_snapshots(self):
        key = uuid4()
        saved = self.profile(key=key)
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertEqual(self.profile(key=key).data["id"], saved.data["id"])
        self.assertEqual(self.profile("New business", key).status_code, 409)
        path = f'/business-profiles/{saved.data["id"]}'
        data = GENERAL | SHOP | {"sender_business_profile": saved.data["id"]}
        booking_key = uuid4()
        booking = post(self.client, booking_key, data)
        self.assertEqual(booking.status_code, 200, booking.data)
        receipt = f'/deliveries/{booking.data["tracking_id"]}'
        snapshot = self.client.get(receipt).json()
        self.assertEqual(snapshot["sender_business_profile"], saved.data["id"])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/business-profiles").data["count"], 0)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.patch(path, {"name": "New"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(path).status_code, 404)
        self.assertEqual(post(self.client, uuid4(), data).status_code, 400)
        self.assertEqual(self.client.get(receipt).status_code, 404)
        self.assertEqual(self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(booking_key)).status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(path, {"name": "Changed", "town": "Tema"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(receipt).json(), snapshot)
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get("/business-profiles").data["count"], 0)
        self.assertEqual(self.client.get(receipt).json(), snapshot)
        self.assertEqual(post(self.client, booking_key, data).data, booking.data)
        self.assertEqual(post(self.client, uuid4(), data).status_code, 400)
        self.assertEqual(self.profile(key=key).status_code, 410)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/business-profiles").status_code, 401)
        self.assertEqual(post(self.client, uuid4(), GENERAL).status_code, 401)

    def test_general_status_tracking_privacy_filters_and_dashboard(self):
        data = GENERAL | SHOP | {"service": "general", "weight_known": "true", "weight": "1.25"}
        result = post(self.client, uuid4(), data)
        self.assertEqual(result.status_code, 200, result.data)
        package = Package.objects.get()
        self.assertFalse(package.clarification_required)
        self.assertEqual(str(package.weight), "1.25")
        self.assertEqual(str(package.value), "125.50")
        advance = f"/advance-status/{package.tracking_id}"
        self.assertEqual(self.client.post(advance).status_code, 403)
        self.assertEqual(self.client.get("/dashboard").data["counts"], {"total": 1, "active": 1, "completed": 0})
        self.assertEqual(self.client.get("/deliveries?purpose=business&service=general").data["count"], 1)
        self.assertEqual(self.client.get("/deliveries?purpose=personal").data["count"], 0)
        self.assertEqual(self.client.get("/deliveries?purpose=other").status_code, 400)
        public = APIClient()
        self.client.force_authenticate(self.staff)
        for phase in GENERAL_STATUS_ORDER:
            if phase != "booking_received":
                self.assertEqual(self.client.post(advance).data["status"], phase)
            tracking = public.get(f"/track/{package.tracking_id}").data
            self.assertEqual(set(tracking), {"tracking_id", "status", "status_display", "created_at", "updated_at"})
            self.assertEqual(tracking["status"], phase)
        self.assertEqual(self.client.post(advance).status_code, 409)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/dashboard").data["counts"], {"total": 1, "active": 0, "completed": 1})

    def test_addresses_can_be_saved_after_booking_without_entering_an_optional_region(self):
        receipt = post(self.client, uuid4(), GENERAL)
        data = {"label": "Shop", "contact_name": "Ama", "phone": "0241234567", "address": "Shop 123",
                "town": "Accra", "booking_side": "pickup", "booking_code": receipt.data["tracking_id"]}
        result = self.client.post("/addresses", data, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["region"], "")

    def test_original_receipt_fingerprint_and_unclassified_history(self):
        key = uuid4()
        first = post(self.client, key, PAYLOAD)
        package = Package.objects.get()
        self.assertIsNone(package.purpose)
        self.assertIsNone(package.business_party)
        # Produced by main 116e3bc for this exact legacy multipart payload before the new fields existed.
        self.assertEqual(package.request_fingerprint, "0a60381a458c147cec08f271bc9a44a51c7102d3088779337258b3eb0735e706")
        self.assertEqual(post(self.client, key, PAYLOAD).data, first.data)
        self.assertEqual(self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(key)).data, first.data)
        self.assertEqual(self.client.get(f"/track/{package.tracking_id}").data["status"], "awaiting_pickup")
        self.assertEqual(self.client.get("/deliveries?purpose=personal").data["count"], 0)

    def test_general_photo_retries_keep_one_receipt_and_one_saved_business(self):
        key = uuid4()
        data = GENERAL | SHOP | {"save_sender_business": "true"}
        def submit(content):
            photo = SimpleUploadedFile("parcel.gif", content, content_type="image/gif")
            return post(self.client, key, data | {"photo": photo})
        with mocked_storage() as upload:
            first = submit(GIF)
            self.assertEqual(first.status_code, 200, first.data)
            self.assertEqual(submit(GIF).data, first.data)
            self.assertEqual(submit(GIF + b"changed").status_code, 409)
            self.assertEqual(upload.call_count, 1)
        self.assertEqual(BusinessProfile.objects.count(), 1)
        self.assertIsNotNone(Package.objects.get().private_photo_id)

@skipUnless(connection.vendor == "postgresql", "Concurrent booking attempts need PostgreSQL row locks")
class ConcurrentGeneralBookingTests(TransactionTestCase):
    def test_competing_requests_create_one_owned_business_and_one_receipt(self):
        owner = get_user_model().objects.create_user("concurrent-general")
        key = uuid4()
        ready = Barrier(2)

        def send():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(owner)
                ready.wait(timeout=10)
                response = post(client, key, GENERAL | SHOP | {"save_sender_business": "true"})
                return response.status_code, response.data
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = [job.result() for job in [pool.submit(send), pool.submit(send)]]
        self.assertEqual(first[0], 200, first)
        self.assertEqual(first, second)
        self.assertEqual(Package.objects.get().sender_business_profile_id, BusinessProfile.objects.get().pk)
