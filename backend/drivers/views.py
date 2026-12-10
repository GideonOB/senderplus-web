from django.db.models import Case, CharField, F, OuterRef, Subquery, Value, When
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.supabase_auth import SupabaseAuthentication
from .models import Decision, Driver, Pairing


def current_state(subject, reference, now):
    # Expiry applies to the latest effective decision. Never revive an older approval.
    decisions = Decision.objects.filter(**{subject: OuterRef(reference)}, effective_at__lte=now)
    states = decisions.annotate(state=Case(
        When(expires_at__lte=now, then=Value("expired")), default=F("outcome"), output_field=CharField(),
    ))
    return Subquery(states.values("state")[:1])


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
                pairings = Pairing.objects.filter(driver=driver).annotate(
                    pairing_state=current_state("pairing", "pk", now),
                    vehicle_state=current_state("vehicle", "vehicle_id", now),
                ).filter(pairing_state="approved", vehicle_state="approved").order_by("vehicle__label")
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
