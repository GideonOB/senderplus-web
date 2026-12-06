import hashlib
import json
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, permissions, status
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import CanManageDeliveries

from .models import Package
from .serializers import (
    BookingCreateSerializer,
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
    parser_classes = [FormParser, MultiPartParser]

    def get(self, request):
        key = booking_key(request)
        package = get_object_or_404(Package, booked_by=request.user, idempotency_key=key)
        return booking_receipt(package)

    def post(self, request):
        if request.headers.get("Idempotency-Key") or any(
            field in request.data for field in ("service", "booking_role", "weight_known")
        ):
            return self.submit_booking(request)
        serializer = PackageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return booking_receipt(serializer.save(
            booked_by=request.user if request.user.is_authenticated else None,
        ))

    def submit_booking(self, request):
        key = booking_key(request)
        upload = request.FILES.get("photo")
        if upload and upload.size > 10 * 1024 * 1024:
            raise ValidationError({"photo": "Choose an image no larger than 10 MB."})
        if "photo" in request.data and not upload:
            raise ValidationError({"photo": "Choose an image file."})
        fingerprint = booking_fingerprint(request.data)
        with transaction.atomic():
            # Lock an existing row so concurrent first-use requests cannot both
            # write a package photo before the unique constraint is checked.
            owner = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            package = Package.objects.filter(booked_by=owner, idempotency_key=key).first()
            if package is not None:
                if package.request_fingerprint != fingerprint:
                    return Response({"detail": "This booking key already belongs to a different request."}, status=409)
                return booking_receipt(package)
            serializer = BookingCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            package = serializer.save(booked_by=owner, idempotency_key=key, request_fingerprint=fingerprint)
        return booking_receipt(package)


class TrackPackageView(APIView):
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
        return super().get_queryset().order_by("-created_at", "-pk")


@method_decorator(never_cache, name="dispatch")
class MyDeliveryDetailView(BookedDeliveriesMixin, generics.RetrieveAPIView):
    serializer_class = PackageDetailSerializer
    lookup_field = "tracking_id"


class AdvanceStatusView(APIView):
    permission_classes = [CanManageDeliveries]

    def post(self, request, tracking_id: str):
        package = get_object_or_404(Package, tracking_id=tracking_id)
        if not package.advance_status():
            return Response({"detail": "This delivery has no next status."}, status=409)
        serializer = PackageDetailSerializer(package)
        return Response(serializer.data, status=status.HTTP_200_OK)
