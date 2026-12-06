"""Durable booking email with explicit SMTP acceptance and ambiguous outcomes."""

import smtplib
from datetime import timedelta
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.mail.backends.smtp import EmailBackend
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from accounts.models import CustomerProfile

from .models import BookingEmail

MAX_ATTEMPTS = 4
LEASE_TIME = timedelta(minutes=15)
State = BookingEmail.State


def verified_email(user):
    if not user or not user.is_active or not CustomerProfile.objects.filter(user=user, email_verified=True).exists():
        return None
    try:
        validate_email(user.email)
    except ValidationError:
        return None
    return user.email


def enqueue_confirmation(booking, owner):
    recipient = verified_email(owner)
    if recipient:
        BookingEmail.objects.create(booking=booking, recipient=recipient)


def validate_configuration():
    origin = urlsplit(settings.CUSTOMER_WEB_ORIGIN)
    if (origin.scheme != "https" or not origin.hostname or origin.username or origin.password
            or origin.path not in ("", "/") or origin.query or origin.fragment
            or not all((settings.BOOKING_EMAIL_HOST, settings.BOOKING_EMAIL_USER,
                        settings.BOOKING_EMAIL_PASSWORD, settings.BOOKING_EMAIL_FROM))):
        raise ValueError("Booking email requires SMTP settings and a valid HTTPS CUSTOMER_WEB_ORIGIN.")
    try:
        validate_email(settings.BOOKING_EMAIL_FROM)
    except ValidationError:
        raise ValueError("BOOKING_EMAIL_FROM must be a valid sender address.") from None


def message_for(item, connection):
    booking = item.booking
    origin = settings.CUSTOMER_WEB_ORIGIN.rstrip("/")
    tracking = urlencode({"code": booking.tracking_id})
    return EmailMessage(
        "Sender+ booking confirmation",
        f"Your booking was received.\n\nTracking code: {booking.tracking_id}\n"
        f"Service: {booking.get_service_display()}\n\n"
        f"Sign in to view your booking: {origin}/deliveries/{booking.tracking_id}\n"
        f"Public status: {origin}/track?{tracking}\n\n"
        "Keep your tracking code and check the booking page for updates.\n",
        settings.BOOKING_EMAIL_FROM, [item.recipient], connection=connection,
    )


def smtp_result(item):
    connection = EmailBackend(
        host=settings.BOOKING_EMAIL_HOST, port=settings.BOOKING_EMAIL_PORT,
        username=settings.BOOKING_EMAIL_USER, password=settings.BOOKING_EMAIL_PASSWORD,
        use_tls=True, timeout=12,
    )
    try:
        try:
            connection.open()
        except smtplib.SMTPResponseException as error:
            return (State.QUEUED if error.smtp_code < 500 else State.FAILED), "smtp_connection_rejected"
        except (smtplib.SMTPException, OSError):
            return State.QUEUED, "smtp_connection_failed"
        try:
            if message_for(item, connection).send() == 1:
                return State.ACCEPTED, ""
            return State.UNCERTAIN, "smtp_acceptance_unknown"
        except smtplib.SMTPRecipientsRefused as error:
            code = next(iter(error.recipients.values()), (550, ""))[0]
            return (State.QUEUED if code < 500 else State.FAILED), "smtp_recipient_rejected"
        except smtplib.SMTPResponseException as error:
            return (State.QUEUED if error.smtp_code < 500 else State.FAILED), "smtp_message_rejected"
        except (smtplib.SMTPException, OSError):
            return State.UNCERTAIN, "smtp_acceptance_unknown"
    finally:
        try:
            connection.close()
        except (smtplib.SMTPException, OSError):
            pass


@transaction.atomic
def claim_due(now, tracking_code=None):
    pending = BookingEmail.objects.all()
    if tracking_code:
        pending = pending.filter(booking__tracking_id=tracking_code)
    item = pending.select_for_update(skip_locked=True, of=("self",)).filter(
        state=State.QUEUED, next_attempt_at__lte=now,
    ).order_by("next_attempt_at", "pk").first()
    if item:
        item.state = State.SENDING
        item.attempts += 1
        item.lease = uuid4()
        item.lease_expires_at = now + LEASE_TIME
        item.save(update_fields=["state", "attempts", "lease", "lease_expires_at", "updated_at"])
    return item


def process_due(limit, tracking_code=None):
    if transaction.get_connection().in_atomic_block:
        raise RuntimeError("Booking confirmation processing must run outside a transaction.")
    validate_configuration()
    now = timezone.now()
    leases = BookingEmail.objects.filter(state=State.SENDING, lease_expires_at__lte=now)
    if tracking_code:
        leases = leases.filter(booking__tracking_id=tracking_code)
    expired = leases.update(
        state=State.UNCERTAIN, last_error="processor_interrupted",
        lease=None, lease_expires_at=None, updated_at=now,
    )
    results = {State.UNCERTAIN: expired}
    for _ in range(limit):
        item = claim_due(timezone.now(), tracking_code)
        if not item:
            break
        if verified_email(item.booking.booked_by) != item.recipient:
            state, error = State.FAILED, "recipient_no_longer_verified"
        else:
            state, error = smtp_result(item)
        if state == State.QUEUED and item.attempts >= MAX_ATTEMPTS:
            state = State.FAILED
        now = timezone.now()
        if BookingEmail.objects.filter(pk=item.pk, state=State.SENDING, lease=item.lease).update(
            state=state, last_error=error, lease=None, lease_expires_at=None, updated_at=now,
            next_attempt_at=now + timedelta(minutes=5 * 2 ** (item.attempts - 1)),
        ):
            results[state] = results.get(state, 0) + 1
    return results
