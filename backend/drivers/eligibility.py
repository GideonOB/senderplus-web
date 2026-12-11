from django.db.models import Case, CharField, F, OuterRef, Subquery, Value, When
from django.utils import timezone

from accounts.models import UserRole
from .models import Decision, Pairing


def current_state(subject, reference, now):
    # Expiry applies to the latest effective decision. Never revive an older approval.
    decisions = Decision.objects.filter(**{subject: OuterRef(reference)}, effective_at__lte=now)
    states = decisions.annotate(state=Case(
        When(expires_at__lte=now, then=Value("expired")), default=F("outcome"), output_field=CharField(),
    ))
    return Subquery(states.values("state")[:1])


def eligible_pairings(now=None):
    now = now or timezone.now()
    return Pairing.objects.filter(
        driver__user__is_active=True, driver__user__senderplus_roles__role=UserRole.Role.DRIVER,
    ).annotate(
        driver_state=current_state("driver", "driver_id", now),
        vehicle_state=current_state("vehicle", "vehicle_id", now),
        pairing_state=current_state("pairing", "pk", now),
    ).filter(driver_state="approved", vehicle_state="approved", pairing_state="approved")
