from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from .models import Package, SavedAddress, SupportInternalNote, SupportMessage, SupportRequest

User = get_user_model()
ADDRESS = {
    "label": "Shop", "contact_name": "Ama", "phone": "0241234567",
    "address": "Actual station", "town": "Kumasi", "region": "Ashanti",
    "is_default": True,
}
TICKET = {"category": "delivery", "subject": "Booking question", "message": "Can you check this?"}


def authenticated(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def create(client, url, payload, key=None):
    return client.post(url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid4()))


def package(owner, **overrides):
    return Package.objects.create(**({
        "booked_by": owner, "sender_name": "Collection contact", "sender_phone": "+233241234567",
        "sender_address": "Actual station", "recipient_name": "Dropoff contact", "recipient_phone": "+233551234567",
        "recipient_address": "Campus hall", "package_name": "Books", "package_type": "Box", "weight": 1,
    } | overrides))


class CustomerExperienceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner")
        cls.other = User.objects.create_user("other")

    def setUp(self):
        self.client = authenticated(self.owner)
        self.other_client = authenticated(self.other)

    def test_dashboard_search_filters_and_page_are_account_scoped(self):
        for _ in range(23):
            package(self.owner, description="Ceramics", service="doorstep", status="awaiting_pickup")
        finished = package(self.owner, status="delivered")
        hidden = package(self.other, description="Ceramics", service="doorstep", status="awaiting_pickup")
        package(None, description="Ceramics")
        data = self.client.get("/dashboard").data
        self.assertEqual(data["counts"], {"total": 24, "completed": 1, "active": 23})
        self.assertEqual(len(data["recent"]), 5)
        self.assertEqual(len(data["active"]), 5)
        self.assertEqual(data["recent"][0]["tracking_id"], finished.tracking_id)
        self.assertEqual(self.other_client.get("/dashboard").data["counts"]["total"], 1)
        url = "/deliveries?q=ceramics&service=doorstep&status=awaiting_pickup"
        self.assertEqual(len(self.client.get(url).data["results"]), 20)
        page2 = self.client.get(url + "&page=2").data
        self.assertEqual(page2["count"], 23)
        self.assertEqual(len(page2["results"]), 3)
        self.assertFalse(self.client.get("/deliveries", {"q": hidden.tracking_id}).data["results"])
        for bad in ({"status": "unknown"}, {"service": "unknown"}, {"q": "x" * 101}):
            self.assertEqual(self.client.get("/deliveries", bad).status_code, 400)
        self.assertEqual(APIClient().get("/dashboard").status_code, 401)

    def test_address_sides_default_retry_delete_and_snapshot(self):
        delivery = package(self.owner)
        pickup = ADDRESS | {"booking_code": delivery.tracking_id, "booking_side": "pickup"}
        dropoff = pickup | {"booking_side": "delivery", "label": "Campus", "address": "Actual hall"}
        key = uuid4()
        response = create(self.client, "/addresses", pickup, key)
        self.assertEqual(response.status_code, 201, response.data)
        first = response.data["id"]
        self.assertEqual(response.data["phone"], "+233241234567")
        self.assertEqual(create(self.client, "/addresses", pickup, key).data["id"], first)
        self.assertEqual(create(self.client, "/addresses", pickup).data["id"], first)
        self.assertEqual(create(self.client, "/addresses", pickup | {"contact_name": "Different"}, key).status_code, 409)
        self.assertEqual(create(self.other_client, "/addresses", pickup).status_code, 404)
        second = create(self.client, "/addresses", dropoff).data["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.client.get("/addresses").data["results"][0]["id"], second)
        url = f"/addresses/{first}"
        self.assertEqual(self.other_client.get(url).status_code, 404)
        self.assertEqual(self.other_client.patch(url, {"is_default": True}).status_code, 404)
        self.assertEqual(self.other_client.delete(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"address": "Another location", "is_default": True}).status_code, 200)
        self.assertFalse(SavedAddress.objects.get(pk=second).is_default)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(create(self.client, "/addresses", pickup, key).status_code, 410)
        self.assertEqual(SavedAddress.objects.get(pk=first).address, "")
        self.assertFalse(SavedAddress.objects.filter(is_default=True).exists())
        delivery.refresh_from_db()
        self.assertEqual(delivery.sender_address, "Actual station")

    def test_support_ownership_messages_replay_rate_and_privacy(self):
        delivery = package(self.owner)
        payload = TICKET | {"category": "cancellation", "tracking_id": delivery.tracking_id}
        key = uuid4()
        self.assertEqual(create(self.other_client, "/support-requests", payload).status_code, 404)
        ticket = create(self.client, "/support-requests", payload, key)
        self.assertEqual(ticket.status_code, 201, ticket.data)
        self.assertEqual(create(self.client, "/support-requests", payload, key).data, ticket.data)
        self.assertEqual(create(self.client, "/support-requests", payload | {"message": "Changed"}, key).status_code, 409)
        path = f'/support-requests/{ticket.data["reference"]}'
        record = SupportRequest.objects.get()
        SupportInternalNote.objects.create(ticket=record, message="Internal note")
        SupportMessage.objects.create(ticket=record, message="Staff reply", from_staff=True)
        self.assertEqual(self.other_client.get(path).status_code, 404)
        self.assertEqual(self.other_client.get(path + "/messages").status_code, 404)
        self.assertEqual(create(self.other_client, path + "/messages", {"message": "Other"}).status_code, 404)
        message_key = uuid4()
        reply = {"message": "Follow-up", "from_staff": True}
        self.assertEqual(create(self.client, path + "/messages", reply, message_key).status_code, 201)
        self.assertFalse(create(self.client, path + "/messages", reply, message_key).data["from_staff"])
        self.assertEqual(create(self.client, path + "/messages", {"message": "Changed"}, message_key).status_code, 409)
        self.assertEqual([entry["message"] for entry in self.client.get(path + "/messages").data["results"]], ["Follow-up", "Staff reply"])
        self.assertNotIn("Internal note", self.client.get(path).content.decode())
        self.assertEqual(self.client.patch(path, {"status": "resolved"}).status_code, 405)
        self.assertEqual(self.client.post(f"/advance-status/{delivery.tracking_id}").status_code, 403)
        for _ in range(4):
            self.assertEqual(create(self.client, "/support-requests", TICKET).status_code, 201)
        self.assertEqual(create(self.client, "/support-requests", TICKET).status_code, 429)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, "waiting_bus")
        self.assertEqual(delivery.recipient_address, "Campus hall")

    def test_staff_can_reply_and_add_separate_internal_note_with_permissions(self):
        ticket = SupportRequest.objects.get(pk=SupportRequest.objects.create(
            owner=self.owner, request_key=uuid4(), request_digest="", **TICKET,
        ).pk)
        staff = User.objects.create_user("staff", is_staff=True)
        admin_url = f"/admin/packages/supportrequest/{ticket.pk}/change/"
        client = APIClient()
        client.force_login(staff)
        self.assertEqual(client.get(admin_url).status_code, 403)
        staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="packages", codename__in=(
            "change_supportrequest", "add_supportmessage", "add_supportinternalnote",
        )))
        response = client.post(admin_url, {
            "status": "in_review", "_save": "Save",
            "messages-TOTAL_FORMS": "1", "messages-INITIAL_FORMS": "0", "messages-0-message": "Staff response",
            "internal_notes-TOTAL_FORMS": "1", "internal_notes-INITIAL_FORMS": "0", "internal_notes-0-message": "Staff-only detail",
        })
        self.assertEqual(response.status_code, 302, getattr(response, "context_data", None))
        self.assertEqual(SupportMessage.objects.get().author, staff)
        self.assertTrue(SupportMessage.objects.get().from_staff)
        self.assertEqual(SupportInternalNote.objects.get().author, staff)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "in_review")

    @override_settings(CUSTOMER_SUPPORT_CHANNELS={"email": "confirmed@example.com"})
    def test_help_is_public_and_only_exposes_configured_channels(self):
        self.assertEqual(APIClient().get("/help").data, {"email": "confirmed@example.com"})


@skipUnless(connection.vendor == "postgresql", "Default serialization requires PostgreSQL")
class CustomerExperienceConcurrencyTests(TransactionTestCase):
    def test_concurrent_defaults_and_duplicate_support_posts(self):
        owner = User.objects.create_user("concurrent")
        ticket_key = uuid4()
        gate = Barrier(2)

        def request_pair(index):
            try:
                client = authenticated(owner)
                gate.wait(timeout=10)
                address = create(client, "/addresses", ADDRESS | {"label": f"Address {index}"})
                ticket = create(client, "/support-requests", TICKET, ticket_key)
                return address.status_code, ticket.data["reference"]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(request_pair, range(2))
        self.assertEqual(first, second)
        self.assertEqual(first[0], 201)
        self.assertEqual(SavedAddress.objects.filter(is_default=True).count(), 1)
        self.assertEqual(SupportRequest.objects.count(), 1)
