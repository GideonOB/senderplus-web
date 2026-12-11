import hashlib
import json
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, permissions, status
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle

from accounts.permissions import CanManageDeliveries

from .booking_email import enqueue_confirmation
from .models import Package, PrivateMedia, STATUS_CHOICES, TERMINAL_STATUSES
from .photo_parser import BoundedPhotoParser
from .private_media import attach_photo, stage_photo
from .serializers import (
    BookingCreateSerializer,
    GENERAL_INPUT_FIELDS,
    GeneralBookingSerializer,
    PackageCreateSerializer,
    PackageDetailSerializer,
    PackageSummarySerializer,
    PublicTrackingSerializer,
)


def booking_key(request):
    if not request.user.is_authenticated:
        raise NotAuthenticated()
    try:
        return UUID(request.headers.get("Idempotency-Key", ""))
    except ValueError:
        raise ValidationError({"detail": "A valid Idempotency-Key is required."}) from None


def booking_receipt(package):
    return Response({
        "message": "Package submitted successfully",
        "tracking_id": package.tracking_id,
    })


def booking_fingerprint(data):
    fields = {key: data.getlist(key) for key in BookingCreateSerializer.Meta.fields if key != "photo"}
    # Preserve the exact input set hashed by previous clients. Include new intent only when sent.
    fields.update({key: data.getlist(key) for key in GENERAL_INPUT_FIELDS if key in data})
    # Older receipt fingerprints did not include optional region fields.
    for field in ("pickup_region", "delivery_region"):
        if not fields[field]:
            del fields[field]
    photo = data.get("photo")
    if photo is not None:
        digest = hashlib.sha256()
        for chunk in photo.chunks():
            digest.update(chunk)
        photo.seek(0)
        fields["photo"] = [photo.name, digest.hexdigest()]
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


@method_decorator(never_cache, name="dispatch")
class SubmitPackageView(APIView):
    permission_classes = [permissions.AllowAny]
    parser_classes = [FormParser, BoundedPhotoParser]

    def get(self, request):
        key = booking_key(request)
        package = get_object_or_404(Package, booked_by=request.user, idempotency_key=key)
        return booking_receipt(package)

    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        self.throttle_scope = "booking" if self.request.method == "POST" else None
        return super().get_throttles()

    def post(self, request):
        general = request.data.get("service") == Package.Service.GENERAL or any(
            key in request.data for key in GENERAL_INPUT_FIELDS
        )
        modern = general or request.headers.get("Idempotency-Key") or any(
            field in request.data for field in ("service", "booking_role", "weight_known")
        )
        key = booking_key(request) if modern else None
        owner = request.user if request.user.is_authenticated else None
        uploads = request.FILES.getlist("photo")
        if "photo" in request.data and (len(uploads) != 1 or request.data.get("photo") != uploads[0]):
            raise ValidationError({"photo": "Choose one photo file."})
        upload = uploads[0] if uploads else None
        if upload and not owner:
            raise NotAuthenticated("Sign in to attach a parcel photo.")

        fingerprint = booking_fingerprint(request.data) if key else ""
        if key:
            existing = Package.objects.filter(booked_by=owner, idempotency_key=key).first()
            if existing:
                return self.replay(existing, fingerprint)

        serializer_type = PackageCreateSerializer
        if modern:
            serializer_type = GeneralBookingSerializer if general else BookingCreateSerializer
        serializer = serializer_type(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data.pop("photo", None)
        staged = stage_photo(owner, PrivateMedia.Purpose.PARCEL, upload, "photo") if upload else None

        with transaction.atomic():
            if owner:
                owner = get_user_model().objects.select_for_update().get(pk=owner.pk)
            if key:
                existing = Package.objects.filter(booked_by=owner, idempotency_key=key).first()
                if existing:
                    return self.replay(existing, fingerprint)
            package = serializer.save(
                booked_by=owner, idempotency_key=key, request_fingerprint=fingerprint,
            )
            if staged:
                package.private_photo = attach_photo(staged, owner, PrivateMedia.Purpose.PARCEL)
                package.save(update_fields=["private_photo"])
            enqueue_confirmation(package, owner)
        return booking_receipt(package)

    @staticmethod
    def replay(package, fingerprint):
        if package.request_fingerprint != fingerprint:
            return Response({"detail": "This booking key already belongs to a different request."}, status=409)
        return booking_receipt(package)


class TrackPackageView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tracking"
    permission_classes = [permissions.AllowAny]

    def get(self, request, tracking_id: str):
        package = get_object_or_404(Package, tracking_id=tracking_id)
        serializer = PublicTrackingSerializer(package)
        return Response(serializer.data)


class MyDeliveriesPagination(PageNumberPagination):
    page_size = 20


class BookedDeliveriesMixin:
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Package.objects.filter(booked_by=self.request.user)


@method_decorator(never_cache, name="dispatch")
class MyDeliveryListView(BookedDeliveriesMixin, generics.ListAPIView):
    serializer_class = PackageSummarySerializer
    pagination_class = MyDeliveriesPagination

    def get_queryset(self):
        query = self.request.query_params
        search = query.get("q", "").strip()
        service = query.get("service", "")
        purpose = query.get("purpose", "")
        phase = query.get("status", "")
        errors = {}
        if len(search) > 100:
            errors["q"] = "Use 100 characters or fewer."
        if service and service not in Package.Service.values:
            errors["service"] = "Choose a supported service."
        if purpose and purpose not in Package.Purpose.values:
            errors["purpose"] = "Choose a delivery purpose."
        if phase and phase not in dict(STATUS_CHOICES):
            errors["status"] = "Choose a valid delivery status."
        if errors:
            raise ValidationError(errors)
        deliveries = super().get_queryset()
        if search:
            deliveries = deliveries.filter(
                Q(tracking_id__iexact=search) | Q(package_name__icontains=search) | Q(description__icontains=search)
            )
        if service:
            deliveries = deliveries.filter(service=service)
        if purpose:
            deliveries = deliveries.filter(purpose=purpose)
        if phase:
            deliveries = deliveries.filter(status=phase)
        return deliveries.order_by("-created_at", "-pk")


@method_decorator(never_cache, name="dispatch")
class CustomerDashboardView(BookedDeliveriesMixin, generics.GenericAPIView):
    def get(self, request):
        bookings = self.get_queryset().order_by("-created_at", "-pk")
        complete = Q(status__in=TERMINAL_STATUSES)
        totals = bookings.aggregate(total=Count("pk"), completed=Count("pk", filter=complete))
        totals["active"] = totals["total"] - totals["completed"]
        return Response({
            "counts": totals,
            "active": PackageSummarySerializer(bookings.exclude(complete)[:5], many=True).data,
            "recent": PackageSummarySerializer(bookings[:5], many=True).data,
        })


@method_decorator(never_cache, name="dispatch")
class MyDeliveryDetailView(BookedDeliveriesMixin, generics.RetrieveAPIView):
    serializer_class = PackageDetailSerializer
    lookup_field = "tracking_id"

    def retrieve(self, request, *args, **kwargs):
        from drivers.models import CustodyEvent

        package = self.get_object()
        data = self.get_serializer(package).data
        events = CustodyEvent.objects.filter(assignment__task_id=package.pk, action__in=["arrive", "collect", "deliver"])
        data["milestones"] = list(events.order_by("pk").values("action", "recorded_at"))
        return Response(data)

    def get_queryset(self):
        return super().get_queryset().select_related("confirmation_email")


@method_decorator(never_cache, name="dispatch")
class AdvanceStatusView(APIView):
    permission_classes = [CanManageDeliveries]

    def post(self, request, tracking_id: str):
        package = get_object_or_404(Package, tracking_id=tracking_id)
        if not package.advance_status():
            return Response({"detail": "This delivery has no next status."}, status=409)
        serializer = PackageDetailSerializer(package)
        return Response(serializer.data, status=status.HTTP_200_OK)
