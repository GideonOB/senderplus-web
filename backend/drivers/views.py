from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.supabase_auth import SupabaseAuthentication
from packages.models import TERMINAL_STATUSES, PrivateMedia
from packages.media_views import ParcelPhotoView, grant_photo
from packages.photo_parser import BoundedPhotoParser
from .navigation import evaluate
from .custody import ActionInput, authorized_jobs, progress, record
from .eligibility import current_state, eligible_pairings
from .models import CustodyEvent, Driver
from .routing import active_zones, assess


def access_for(user):
    if not user.is_active:
        raise PermissionDenied()
    now = timezone.now()
    driver = Driver.objects.filter(user=user).annotate(review=current_state("driver", "pk", now)).first()
    state = "no_application"
    vehicles = []
    if driver:
        state = driver.review or "pending"
        if state == "approved":
            if not user.senderplus_roles.filter(role=UserRole.Role.DRIVER).exists():
                state = "role_required"
            else:
                pairings = eligible_pairings(now).filter(driver=driver).order_by("vehicle__label")
                vehicles = [{"id": pk, "label": label} for pk, label in pairings.values_list("vehicle_id", "vehicle__label")]
                state = "ready" if vehicles else "vehicle_required"
    return {"kind": driver.kind if driver else None, "driver_review": (driver.review or "pending") if driver else None,
            "state": state, "eligible_vehicles": vehicles}


@method_decorator(never_cache, name="dispatch")
class DriverStatus(APIView):
    authentication_classes = [SupabaseAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(access_for(request.user))


class VehicleAccess(DriverStatus):
    def get(self, request, vehicle_id):
        for vehicle in access_for(request.user)["eligible_vehicles"]:
            if vehicle["id"] == vehicle_id:
                return Response(vehicle)
        raise PermissionDenied("You are not cleared to use this vehicle.")


def current_jobs(user):
    return authorized_jobs(user).exclude(task__status__in=TERMINAL_STATUSES).select_related("task", "pairing__vehicle").order_by("assigned_at", "pk")


def job_summary(row):
    return {"id": row.pk, "tracking": row.task.tracking_id}


class Today(DriverStatus):
    def get(self, request):
        return Response([job_summary(row) for row in current_jobs(request.user)])


class JobDetail(DriverStatus):
    def get(self, request, assignment_id):
        row = get_object_or_404(current_jobs(request.user), pk=assignment_id)
        booking = row.task
        review = booking.route_reviews.order_by("-pk").first()

        state = progress(row)
        # A road can close even after pickup. Keep custody and manual directions
        # available, but only offer navigation for the currently eligible route.
        zones = list(active_zones())
        if assess(booking, row.pairing.vehicle, review, zones).state == "Eligible":
            state["reviewed_route"] = {"id": review.pk, "waypoints": review.waypoints}
            if state["stage"] == "assigned":
                status, route = evaluate(row, review, zones)
                state.update(approach_status=status, approach_review_required=route is None, reviewed_approach=route)
        else:
            state["reviewed_route"] = None
            state["route_review_required"] = True
            if "collect" in state["actions"]:
                state["actions"].remove("collect")

        def directions(stop):
            if review:
                return {field: getattr(review, f"{stop}_{field}") for field in ("entrance", "landmark", "pin")}
            if stop == "pickup" and row.pickup_latitude is not None and row.pickup_longitude is not None:
                return {"pin": [float(row.pickup_latitude), float(row.pickup_longitude)]}
            return {"pin": None}

        return Response({
            **job_summary(row), **state, "parcel": booking.package_name, "description": booking.description,
            "handling": booking.handling, "vehicle": row.pairing.vehicle.label,
            "pickup": {"address": booking.sender_address, "area": booking.pickup_area, "region": booking.pickup_region,
                       "gps": booking.pickup_gps, "instructions": booking.pickup_instructions,
                       "contact": booking.sender_name, "phone": booking.sender_phone,
                       "operator": booking.transport_operator, "reference": booking.parcel_reference,
                       "arrival": booking.expected_arrival,
                       **directions("pickup")},
            "delivery": {"address": booking.recipient_address, "area": booking.delivery_area,
                         "region": booking.delivery_region, "gps": booking.delivery_gps,
                         "instructions": booking.delivery_instructions, "contact": booking.recipient_name,
                         "phone": booking.recipient_phone, "campus": booking.campus, "hall": booking.hall, **directions("delivery")},
        })


def receipt(event):
    return Response({"id": event.pk, "action": event.action, "custody": event.custody,
                     "status": event.status, "recorded_at": event.recorded_at})


class JobAction(DriverStatus):
    http_method_names = ["post", "options"]
    parser_classes = [BoundedPhotoParser, JSONParser]

    def post(self, request, assignment_id):
        row = get_object_or_404(authorized_jobs(request.user), pk=assignment_id)
        if not isinstance(request.data, dict) or set(request.data) - set(ActionInput().fields):
            raise ValidationError("Unexpected job action field.")
        if hasattr(request.data, "getlist") and any(len(request.data.getlist(k)) > 1 for k in request.data):
            raise ValidationError("Submit one value per field.")
        serializer = ActionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        return receipt(record(row, request.user, **serializer.validated_data))


class ActionReceipt(DriverStatus):
    def get(self, request, assignment_id, version, request_id):
        event = get_object_or_404(
            CustodyEvent, assignment__in=authorized_jobs(request.user), assignment_id=assignment_id,
            assignment__version=version, actor=request.user, request_id=request_id,
        )
        return receipt(event)


class ProofView(ParcelPhotoView):
    def get(self, request, tracking_id):
        event = get_object_or_404(
            CustodyEvent.objects.select_related("private_photo"), assignment__task__booked_by=request.user,
            assignment__task__tracking_id=tracking_id, action="deliver",
        )
        return grant_photo(event, request.user, PrivateMedia.Purpose.PROOF)
