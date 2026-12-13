"""All round mutations serialize on the same booking row as manual dispatch."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .approach import latest_reviews
from .dispatch import before_pickup, can_dispatch, claim
from .matching import Match, fingerprint, fixes
from .models import Availability, DirectTask, DispatchMode, Driver, NavigationFix, Offer, OfferRound


def close(wave, state, reason, actor=None):
    wave.state = state
    wave.reason = reason
    wave.closed_by = actor
    wave.closed_at = timezone.now()
    wave.next_check = None
    wave.save()
    wave.offers.filter(outcome="pending").update(
        outcome="lost" if state == "awarded" else "revoked", reason=reason, resolved_at=wave.closed_at)


def close_open(task, actor, reason):
    wave = task.rounds.filter(state="open").first()
    if wave:
        close(wave, "cancelled", reason, actor)


@transaction.atomic
def operate(task_id, actor, previous, fee=None):
    if not can_dispatch(actor):
        raise PermissionDenied
    task = DirectTask.objects.select_for_update().get(pk=task_id)
    last = task.rounds.order_by("-pk").first()
    if previous != (last.pk if last else 0):
        raise ValidationError("Offers changed. Reload dispatch.")
    if fee is None:
        if not last or last.state != "open":
            raise ValidationError("No open offers.")
        return close(last, "cancelled", "Dispatcher cancelled", actor)
    if (last and last.state == "open") or not before_pickup(task) or task.assignments.exists():
        raise ValidationError("Only unassigned immediate bookings without open offers can be released.")
    match = Match(task)
    if not match.ready():
        raise ValidationError("Review the service zones, road access, pins, route, load class and parcel count.")
    percent = Decimal(str(settings.DRIVER_SHARE_PERCENT)).quantize(Decimal(".01"))
    if fee <= 0 or not 0 < percent <= 100:
        raise ValidationError("Check the fee and pilot percentage.")
    wave = OfferRound.objects.create(
        task=task, dispatcher=actor, zone_name=match.pickup.name, review=match.review,
        fingerprint=fingerprint(task, match.review), fee=fee, percent=percent,
        earnings=(fee * percent / 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP),
        shared=DispatchMode.objects.filter(zone_name=match.pickup.name, shared=True).exists())
    advance(wave, task)
    return wave


def resolve(offer, outcome, reason="", request_id=None, assignment=None):
    offer.outcome = outcome
    offer.reason = reason
    offer.request_id = request_id
    offer.assignment = assignment
    offer.resolved_at = timezone.now()
    offer.save()


def advance(wave, task):
    """Sweep a locked round. Never extend an existing batch's deadline."""
    match = Match(task)
    if not match.current(wave) or not before_pickup(task) or task.assignments.exists():
        return close(wave, "review", "Booking, service area or route changed")
    pending = list(wave.offers.filter(outcome="pending"))
    pool = {f.driver_id: f for f in fixes().filter(driver_id__in=[o.driver_id for o in pending])}
    if pending:
        match.evidence = latest_reviews(match.review, [o.pairing_id for o in pending])
    deadline = None
    for offer in pending:
        if timezone.now() >= offer.deadline:
            resolve(offer, "expired")
        elif reason := match.exclusion(pool.get(offer.driver_id), offer):
            resolve(offer, "revoked", reason)
        else:
            deadline = offer.deadline
    if not deadline:
        if wave.batches >= settings.DRIVER_MAX_BATCHES:
            return close(wave, "review", "Attempt limit reached")
        limit = max(1, min(settings.DRIVER_SHARED_LIMIT, 5)) if wave.shared else 1
        group = match.ranked(wave, limit)
        if not group:
            return close(wave, "review", "No eligible partners remain")
        wave.batches += 1
        deadline = timezone.now() + timedelta(seconds=settings.DRIVER_OFFER_SECONDS)
        Offer.objects.bulk_create([
            Offer(round=wave, driver_id=f.driver_id, pairing_id=f.pairing_id, session=f.session,
                  batch=wave.batches, recipients=len(group), deadline=deadline) for f in group
        ])
    wave.next_check = min(deadline, timezone.now() + timedelta(seconds=settings.DRIVER_REFRESH_SECONDS))
    wave.save()


@transaction.atomic
def respond(driver, offer_id, action, request_id):
    owned = Offer.objects.filter(pk=offer_id, driver=driver)
    task_id = owned.values_list("round__task_id", flat=True).first()
    if not task_id:
        raise PermissionDenied
    task = DirectTask.objects.select_for_update().get(pk=task_id)
    Driver.objects.select_for_update(no_key=True).get(pk=driver.pk)
    offer = owned.select_related("round").get()
    wave = offer.round
    previous = Offer.objects.filter(driver=driver, request_id=request_id).first()
    if previous:
        if previous.pk != offer.pk or previous.outcome != action:
            raise ValidationError("Response identifier already used.")
        return previous
    if offer.outcome != "pending" or wave.state != "open":
        return offer
    match = Match(task)
    fix = fixes().filter(driver=driver).first()
    if timezone.now() >= offer.deadline:
        resolve(offer, "expired")
    elif not match.current(wave):
        resolve(offer, "revoked", "Route or booking changed")
    elif reason := match.exclusion(fix, offer):
        resolve(offer, "revoked", reason)
    elif action == "ignored":
        resolve(offer, action, request_id=request_id)
    elif action == "accepted":
        try:
            row = claim(task, uuid4(), dict(
                pairing_id=offer.pairing_id, dispatcher_id=wave.dispatcher_id, version=1,
                reason=f"Partner accepted offer {offer.pk}"), offer.deadline)
        except ValidationError as error:
            resolve(offer, "expired" if timezone.now() >= offer.deadline else "revoked", error.messages[0])
        else:
            resolve(offer, action, request_id=request_id, assignment=row)
            close(wave, "awarded", "Partner accepted", driver.user)
            return offer
    else:
        raise ValidationError("Unknown response.")
    advance(wave, task)
    return offer


def process_due(limit):
    due = OfferRound.objects.filter(next_check__lte=timezone.now(), state="open").order_by("next_check", "pk")
    for pk, task_id in list(due.values_list("pk", "task_id")[:limit]):
        with transaction.atomic():
            task = DirectTask.objects.select_for_update(skip_locked=True).filter(pk=task_id).first()
            if task:
                wave = OfferRound.objects.filter(pk=pk, state="open", next_check__lte=timezone.now()).first()
                if wave:
                    advance(wave, task)
    # Delete only fixes still stale at write time, even if the phone just refreshed.
    for model in (Availability, NavigationFix):
        stale = model.objects.filter(captured_at__lt=timezone.now() - timedelta(seconds=settings.DRIVER_LOCATION_SECONDS))
        stale.filter(pk__in=list(stale.values_list("pk", flat=True)[:limit])).delete()
