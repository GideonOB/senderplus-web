from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from .eligibility import eligible_pairings
from .matching import Match, fixes
from .approach import location_error
from .models import ApproachReview, Availability, DirectTask, Driver, NavigationFix, Offer, RouteReview
from .custody import progress
from .navigation import evaluate, latest_fix
from .offers import respond
from .routing import active_zones, assess
from .views import DriverStatus, current_jobs


def partner(user, lock=False, leaving=False):
    drivers = Driver.objects.select_for_update() if lock else Driver.objects
    driver = drivers.filter(user=user, kind="partner").first()
    if not driver or (not leaving and not eligible_pairings().filter(driver=driver).exists()):
        raise PermissionDenied
    return driver


class Coordinates(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    accuracy = serializers.FloatField(min_value=0)
    captured_at = serializers.DateTimeField()


class JobLocation(DriverStatus):
    http_method_names = ["post", "options"]

    @transaction.atomic
    def post(self, request, assignment_id):
        jobs = current_jobs(request.user)
        task_id = get_object_or_404(jobs, pk=assignment_id).task_id
        task = DirectTask.objects.select_for_update().get(pk=task_id)
        row = get_object_or_404(current_jobs(request.user), pk=assignment_id)
        if progress(row)["stage"] != "assigned":
            return Response({"detail": "Refresh this job."}, status=409)
        data = Coordinates(data=request.data)
        data.is_valid(raise_exception=True)
        fix = NavigationFix(assignment=row, **data.validated_data)
        last = latest_fix(row)
        if location_error(fix, timezone.now()) or (last and last.captured_at > fix.captured_at):
            return Response({"detail": "Refresh GPS in an open area."}, status=400)
        NavigationFix.objects.update_or_create(assignment=row, defaults={
            **data.validated_data, "received_at": fix.received_at})
        review = task.route_reviews.order_by("-pk").first()
        zones = list(active_zones())
        status = "review"
        if assess(task, row.pairing.vehicle, review, zones).state == "Eligible":
            status, _ = evaluate(row, review, zones, fix, confirm=True)
        return Response({"approach_status": status})


class Location(Coordinates):
    vehicle = serializers.IntegerField(min_value=1)
    session = serializers.UUIDField(required=False)


class AvailabilityView(DriverStatus):
    @transaction.atomic
    def post(self, request):
        if not isinstance(request.data, dict):
            raise serializers.ValidationError("Expected an availability object.")
        leaving = request.data.get("offline") is True
        driver = partner(request.user, lock=True, leaving=leaving)
        if leaving:
            live = Availability.objects.filter(driver=driver).first()
            # Never revert to an older job position (possibly outside a
            # restriction) when the driver stops receiving offers.
            if live:
                fields = ("latitude", "longitude", "accuracy", "captured_at", "received_at")
                NavigationFix.objects.filter(assignment__pairing_id=live.pairing_id,
                    assignment__ended_at=None, captured_at__lt=live.captured_at).update(
                    **{key: getattr(live, key) for key in fields})
                live.delete()
            return Response({"online": False})
        data = Location(data=request.data)
        data.is_valid(raise_exception=True)
        fields = data.validated_data
        pair = eligible_pairings().filter(driver=driver, vehicle_id=fields.pop("vehicle")).first()
        if not pair:
            raise PermissionDenied
        session = fields.pop("session", None)
        if session:
            current = Availability.objects.select_for_update().filter(driver=driver, pairing=pair, session=session).first()
            if not current or location_error(current, timezone.now()) or current.captured_at > fields["captured_at"]:
                return Response({"detail": "Availability changed. Go online again."}, status=409)
        fix = Availability(driver=driver, pairing=pair, session=session or uuid4(), **fields)
        if error := location_error(fix, timezone.now()):
            return Response({"detail": error}, status=400)
        Availability.objects.update_or_create(driver=driver, defaults=dict(fields, pairing=pair, session=fix.session))
        return Response({"online": True, "session": fix.session})


class Inbox(DriverStatus):
    def get(self, request):
        driver = partner(request.user)
        fix = fixes().filter(driver=driver).first()
        error = location_error(fix, timezone.now()) if fix else ""
        if fix and not fix.approved:
            error = "Vehicle eligibility changed. Select an approved vehicle."
        online = bool(fix and not error)
        cards = []
        owned = Offer.objects.filter(driver=driver)
        if online and not fix.busy:
            pending = owned.filter(outcome="pending", session=fix.session, round__state="open",
                                   deadline__gt=timezone.now()).select_related("round__task").order_by("deadline", "pk")
            reviews = Prefetch("round__task__route_reviews", queryset=RouteReview.objects.order_by("-pk")[:1],
                               to_attr="latest_review")
            zones = active_zones()
            batch = list(pending.prefetch_related(reviews)[:20])
            ids = [r.pk for o in batch for r in o.round.task.latest_review]
            evidence = {r.review_id: r for r in ApproachReview.objects.filter(
                review_id__in=ids, pairing_id=fix.pairing_id).order_by("pk")}
            for offer in batch:
                match = Match(offer.round.task, zones)
                if match.review:
                    match.evidence = {fix.pairing_id: evidence.get(match.review.pk)}
                if match.current(offer.round) and not match.exclusion(fix, offer):
                    cards.append(match.preview(offer, fix))
        recent = owned.exclude(outcome="pending").order_by("-resolved_at").values("id", "outcome")[:20]
        return Response(dict(online=online, vehicle=fix.pairing.vehicle_id if fix and fix.approved else None,
                             location_error=error, captured_at=fix.captured_at if fix else None,
                             session=fix.session if online else None, busy=bool(fix and fix.busy),
                             refresh_seconds=settings.DRIVER_REFRESH_SECONDS, offers=cards,
                             gps_seconds=max(10, settings.DRIVER_LOCATION_SECONDS // 3),
                             recent=list(recent), now=timezone.now()))


class Reply(serializers.Serializer):
    request_id = serializers.UUIDField()
    action = serializers.ChoiceField(choices=["accept", "ignore"])


class Respond(DriverStatus):
    def post(self, request, offer_id):
        driver = partner(request.user)
        data = Reply(data=request.data)
        data.is_valid(raise_exception=True)
        action = {"accept": "accepted", "ignore": "ignored"}[data.validated_data["action"]]
        try:
            row = respond(driver, offer_id, action, data.validated_data["request_id"])
        except ValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=409)
        return Response({"id": row.pk, "outcome": row.outcome})


class Receipt(DriverStatus):
    def get(self, request, offer_id, request_id):
        driver = partner(request.user)
        row = Offer.objects.filter(driver=driver, pk=offer_id, request_id=request_id).first()
        return Response({"outcome": row.outcome if row else None})
