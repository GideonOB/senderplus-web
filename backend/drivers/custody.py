from hashlib import sha256

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied

from packages.models import Package, PrivateMedia, TERMINAL_STATUSES
from packages.private_media import attach_photo, stage_photo
from .dispatch import before_pickup, can_dispatch
from .eligibility import eligible_pairings
from .models import Assignment, CustodyEvent, NavigationFix
from .routing import assess


class Conflict(APIException):
    status_code = 409
    default_detail = "This job has changed. Refresh before continuing."


REASONS = ("no_answer", "wrong_address", "refusal", "missing_parcel", "damage")
STEPS = ("retry", "reschedule", "recovery")
NEXT = {"assigned": "arrive", "arrived": "collect", "collected": "deliver"}
STAGES = {"arrive": "arrived", "collect": "collected", "deliver": "delivered"}
STATUSES = {
    Package.Service.GENERAL: {"arrive": "general_awaiting_pickup", "collect": "in_transit", "deliver": "general_delivered"},
    Package.Service.DOORSTEP: {"collect": "out_for_delivery", "deliver": "doorstep_delivered"},
    Package.Service.CAMPUS: {"collect": "en_route_campus", "deliver": "delivered"},
}


class ActionInput(serializers.Serializer):
    request_id = serializers.UUIDField()
    version = serializers.IntegerField(min_value=1)
    revision = serializers.IntegerField(min_value=0)
    device_time = serializers.DateTimeField()
    action = serializers.ChoiceField(choices=(*STAGES, "problem"))
    reason = serializers.ChoiceField(choices=REASONS, required=False, default="")
    photo = serializers.FileField(required=False)

    def validate(self, data):
        if (data["action"] == "problem") != bool(data["reason"]):
            raise serializers.ValidationError("Select a reason only when reporting a problem.")
        if (data["action"] == "deliver") != ("photo" in data):
            raise serializers.ValidationError("Only delivery requires a proof photo.")
        return data


def authorized_jobs(user):
    return Assignment.objects.filter(
        ended_at__isnull=True, pairing__in=eligible_pairings().filter(driver__user=user),
    )


def progress(row):
    last = row.events.order_by("-pk").first()
    # Prompt 2 jobs may already have progressed via the legacy status endpoint.
    stage = last.stage if last else ("assigned" if before_pickup(row.task) else "collected")
    paused = last and last.action in ("problem", "reschedule", "recovery")
    actions = [] if paused or stage not in NEXT else [NEXT[stage], "problem"]
    return {"version": row.version, "revision": last.pk if last else 0, "stage": stage,
            "custody": last.custody if last else ("driver" if stage == "collected" else "sender"),
            "actions": actions}


def record(row, actor, *, request_id, version, revision, action, reason="", device_time=None, photo=None):
    digest = sha256()
    if photo:
        for chunk in photo.chunks():
            digest.update(chunk)
        photo.seek(0)
    fields = dict(actor_id=actor.pk, action=action, reason=reason, device_time=device_time,
                  previous_event_id=revision or None, photo_digest=digest.hexdigest() if photo else "")
    if version != row.version:
        raise Conflict()
    staged = None
    # A replay can recover a committed delivery even during a Storage outage.
    # Check the authoritative revision and idempotency key under the booking lock.
    if photo and action in progress(row)["actions"]:
        staged = stage_photo(row.task.booked_by, PrivateMedia.Purpose.PROOF, photo, "photo")

    with transaction.atomic():
        task = Package.objects.select_for_update().get(pk=row.task_id)
        if action in STEPS:
            if not can_dispatch(actor):
                raise PermissionDenied()
            jobs = Assignment.objects.filter(ended_at__isnull=True)
        else:
            jobs = authorized_jobs(actor)
        current = get_object_or_404(jobs, pk=row.pk, version=version)
        replay = current.events.filter(request_id=request_id).first()
        if replay:
            if any(getattr(replay, key) != value for key, value in fields.items()):
                raise Conflict("This request ID was already used for a different action.")
            return replay
        state = progress(current)
        if revision != state["revision"] or task.status in TERMINAL_STATUSES:
            raise Conflict()
        if action in STEPS:
            if not current.events.filter(pk=revision, action__in=["problem", "reschedule", "recovery"]).exists():
                raise Conflict()
        elif action not in state["actions"]:
            raise Conflict()
        if action == "collect":
            decision = assess(task, current.pairing.vehicle, task.route_reviews.order_by("-pk").first())
            if decision.state != "Eligible":
                raise Conflict("Contact dispatch before collecting this parcel.")
        if action == "arrive":
            NavigationFix.objects.filter(assignment=current).delete()
        previous = task.status
        task.status = STATUSES[task.service].get(action, previous)
        custody = {"collect": "driver", "deliver": "recipient"}.get(action, state["custody"])
        if action == "deliver" and not staged:
            raise Conflict()
        proof = attach_photo(staged, task.booked_by, PrivateMedia.Purpose.PROOF) if staged else None
        task.save(update_fields=["status", "updated_at"])
        return CustodyEvent.objects.create(
            assignment=current, request_id=request_id, **fields, previous_status=previous, status=task.status,
            previous_stage=state["stage"], stage=STAGES.get(action, state["stage"]), custody=custody,
            private_photo=proof,
        )
