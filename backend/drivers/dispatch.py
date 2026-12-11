from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import UserRole
from packages.models import Package, GENERAL_STATUS_ORDER, DOORSTEP_STATUS_ORDER, STATUS_ORDER
from .eligibility import eligible_pairings
from .models import Assignment, DirectTask


def can_dispatch(user):
    return user.is_active and user.is_staff and (
        user.is_superuser or user.senderplus_roles.filter(role=UserRole.Role.DISPATCHER).exists()
    )


def before_pickup(task):
    stages = {
        Package.Service.GENERAL: GENERAL_STATUS_ORDER[:2],
        Package.Service.DOORSTEP: DOORSTEP_STATUS_ORDER[:1],
        Package.Service.CAMPUS: STATUS_ORDER[:1],
    }
    return task.status in stages.get(task.service, ())


@transaction.atomic
def assign(task_id, dispatcher, pairing_id, version, request_id, reason="", pickup_latitude=None, pickup_longitude=None):
    if not can_dispatch(dispatcher):
        raise PermissionDenied
    # The booking exists even on first assignment. Status advancement locks this same row.
    task = DirectTask.objects.select_for_update().get(pk=task_id)
    payload = dict(pairing_id=pairing_id, dispatcher_id=dispatcher.pk, version=version + 1,
                   reason=reason, pickup_latitude=pickup_latitude, pickup_longitude=pickup_longitude)
    previous = task.assignments.filter(request_id=request_id).first()
    if previous:
        if all(getattr(previous, key) == value for key, value in payload.items()):
            return previous
        raise ValidationError("This submission identifier was already used. Reload the booking.")
    current = task.assignments.filter(ended_at__isnull=True).first()
    if version != (current.version if current else 0):
        raise ValidationError("Dispatch has changed. Reload the booking before assigning.")
    if not before_pickup(task):
        raise ValidationError("This booking is past the pre-pickup stage.")
    if not eligible_pairings().filter(pk=pairing_id).exists():
        raise ValidationError("This driver and vehicle are no longer eligible.")
    if current:
        if not reason.strip():
            raise ValidationError("Enter a reason for reassignment.")
        if current.pairing_id == pairing_id:
            raise ValidationError("Select a different driver or vehicle for reassignment.")
        current.ended_at = timezone.now()
        current.save(update_fields=["ended_at"])
    return Assignment.objects.create(task=task, request_id=request_id, **payload)
