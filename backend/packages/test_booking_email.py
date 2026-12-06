from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import smtplib
from io import StringIO
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import CustomerProfile

from .booking_email import State, claim_due, message_for, process_due, smtp_result
from .models import BookingEmail, Package
from .test_bookings import PAYLOAD, post


@override_settings(
    CUSTOMER_WEB_ORIGIN="https://customer.example.test",
    BOOKING_EMAIL_HOST="smtp.example.test",
    BOOKING_EMAIL_USER="sender@example.test",
    BOOKING_EMAIL_PASSWORD="mock-only",
    BOOKING_EMAIL_FROM="sender@example.test",
)
class BookingEmailTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("verified", email="verified@example.test")
        CustomerProfile.objects.create(user=self.user, email_verified=True, phone_number="", address="")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def book(self, key=None):
        return post(self.client, key or uuid4(), PAYLOAD | {
            "sender_email": "unrelated@example.test", "recipient_email": "another@example.test",
        })

    def test_transactional_intent_replays_safe_recipient_and_links(self):
        key = uuid4()
        result = self.book(key)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(self.book(key).data, result.data)
        self.client.get("/submit-package", HTTP_IDEMPOTENCY_KEY=str(key))
        self.client.get(f'/track/{result.data["tracking_id"]}')
        item = BookingEmail.objects.get()
        self.assertEqual(item.attempts, 0)
        self.assertEqual(item.recipient, self.user.email)
        message = message_for(item, None)
        self.assertEqual(message.to, [self.user.email])
        self.assertIn(f"/deliveries/{item.booking.tracking_id}", message.body)
        self.assertIn(f"/track?code={item.booking.tracking_id}", message.body)
        self.assertNotIn("Shop 123", message.body)
        self.assertNotIn("photo", message.body)
        with patch("packages.booking_email.smtp_result", return_value=(State.ACCEPTED, "")) as send:
            output = StringIO()
            call_command("process_booking_emails", stdout=output)
            self.assertIn("accepted: 1", output.getvalue())
            send.assert_called_once()
        item.refresh_from_db()
        self.assertEqual(item.state, State.ACCEPTED)

    def test_processor_can_target_only_a_controlled_booking(self):
        first = self.book().data["tracking_id"]
        selected = self.book().data["tracking_id"]
        with patch("packages.booking_email.smtp_result", return_value=(State.ACCEPTED, "")) as send:
            call_command("process_booking_emails", "--tracking-code", selected, stdout=StringIO())
            self.assertEqual(send.call_args.args[0].booking.tracking_id, selected)
        self.assertEqual(BookingEmail.objects.get(booking__tracking_id=first).state, State.QUEUED)

    def test_smtp_classifies_pre_send_retry_and_ambiguous_acceptance(self):
        self.book()
        item = BookingEmail.objects.get()
        with patch("packages.booking_email.EmailBackend") as backend:
            sender = backend.return_value
            sender.open.side_effect = TimeoutError()
            self.assertEqual(smtp_result(item), (State.QUEUED, "smtp_connection_failed"))
            sender.open.side_effect = None
            sender.send_messages.side_effect = smtplib.SMTPDataError(451, b"temporary")
            self.assertEqual(smtp_result(item), (State.QUEUED, "smtp_message_rejected"))
            sender.send_messages.side_effect = TimeoutError()
            self.assertEqual(smtp_result(item), (State.UNCERTAIN, "smtp_acceptance_unknown"))
            sender.send_messages.side_effect = None
            sender.send_messages.return_value = 1
            self.assertEqual(smtp_result(item), (State.ACCEPTED, ""))

    def test_unverified_balance_and_changed_email(self):
        CustomerProfile.objects.filter(user=self.user).update(email_verified=False)
        self.assertEqual(self.book().status_code, 200)
        self.assertFalse(BookingEmail.objects.exists())
        CustomerProfile.objects.filter(user=self.user).update(email_verified=True)
        self.book()
        self.user.email = "changed@example.test"
        self.user.save(update_fields=["email"])
        with patch("packages.booking_email.smtp_result") as send:
            process_due(1)
            send.assert_not_called()
        self.assertEqual(BookingEmail.objects.get().last_error, "recipient_no_longer_verified")

    def test_retry_cap_and_ambiguous_send_preserve_booking(self):
        self.book()
        with patch("packages.booking_email.smtp_result", return_value=(State.QUEUED, "smtp_connection_failed")) as send:
            for attempt in range(4):
                process_due(1)
                item = BookingEmail.objects.get()
                self.assertEqual(item.attempts, attempt + 1)
                self.assertGreater(item.next_attempt_at, timezone.now())
                BookingEmail.objects.update(next_attempt_at=timezone.now())
            process_due(1)
            self.assertEqual(send.call_count, 4)
        self.assertEqual(BookingEmail.objects.get().state, State.FAILED)
        self.book()
        item = claim_due(timezone.now())
        BookingEmail.objects.filter(pk=item.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        with patch("packages.booking_email.smtp_result") as send:
            process_due(2)
            send.assert_not_called()
        item.refresh_from_db()
        self.assertEqual(item.state, State.UNCERTAIN)
        self.assertEqual(Package.objects.count(), 2)
        self.book()
        with patch("packages.booking_email.smtp_result", return_value=(State.UNCERTAIN, "smtp_acceptance_unknown")) as send:
            process_due(1)
            process_due(1)
            send.assert_called_once()

    @skipUnless(connection.vendor == "postgresql", "Row locking requires PostgreSQL")
    def test_concurrent_processors_claim_once(self):
        self.book()
        gate = Barrier(2)

        def run(_):
            try:
                gate.wait(timeout=10)
                return process_due(1)
            finally:
                connections.close_all()

        with patch("packages.booking_email.smtp_result", return_value=(State.ACCEPTED, "")) as send:
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(run, range(2)))
            self.assertEqual(send.call_count, 1)
        self.assertEqual(BookingEmail.objects.get().state, State.ACCEPTED)
