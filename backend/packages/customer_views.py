import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, permissions, serializers
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response

from accounts.phones import normalize_ghana_phone
from accounts.serializers import GHANA_REGIONS

from .models import BusinessProfile, Package, SavedAddress, SupportMessage, SupportRequest
from .views import MyDeliveriesPagination, booking_key


def digest(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def lock_owner(request):
    return get_user_model().objects.select_for_update().get(pk=request.user.pk)


def conflicting_request():
    return Response({"detail": "This request key was already used for different details."}, status=409)


def owned_booking(user, code):
    return get_object_or_404(Package, booked_by=user, tracking_id=code)


class AddressSerializer(serializers.ModelSerializer):
    region = serializers.ChoiceField(choices=GHANA_REGIONS, required=False, allow_blank=True)
    booking_code = serializers.CharField(source="booking.tracking_id", read_only=True, default=None)

    class Meta:
        model = SavedAddress
        fields = [
            "id", "label", "contact_name", "phone", "address", "town", "region",
            "ghana_post_gps", "campus", "hall", "instructions", "is_default",
            "booking_code", "booking_side",
        ]
        read_only_fields = ["booking_side"]

    def validate_phone(self, value):
        return normalize_ghana_phone(value)

class AddressSourceSerializer(serializers.Serializer):
    booking_code = serializers.CharField(max_length=32, required=False)
    booking_side = serializers.ChoiceField(choices=SavedAddress.BookingSide.values, required=False)

    def validate(self, attrs):
        if ("booking_code" in attrs) != ("booking_side" in attrs):
            raise ValidationError({"detail": "Specify both a booking and its address side."})
        return attrs


@method_decorator(never_cache, name="dispatch")
class CustomerCollection(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = MyDeliveriesPagination

    def page(self, queryset, serializer):
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(serializer(page, many=True).data)


class BusinessSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessProfile
        fields = ["id", "name", "address", "town"]
        read_only_fields = ["id"]


class BusinessCollection(CustomerCollection):
    def get(self, request):
        rows = BusinessProfile.objects.filter(owner=request.user, removed=False).order_by("name", "pk")
        return self.page(rows, BusinessSerializer)

    @transaction.atomic
    def post(self, request):
        key = booking_key(request)
        owner = lock_owner(request)
        serializer = BusinessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        signature = digest(serializer.validated_data)
        existing = BusinessProfile.objects.filter(owner=owner, request_key=key).first()
        if existing:
            if existing.request_digest != signature:
                return conflicting_request()
            if existing.removed:
                return Response({"detail": "This saved business was removed."}, status=410)
            return Response(BusinessSerializer(existing).data)
        business = serializer.save(owner=owner, request_key=key, request_digest=signature)
        return Response(BusinessSerializer(business).data, status=201)


class BusinessDetail(CustomerCollection):
    def business(self, owner, pk):
        return get_object_or_404(BusinessProfile, owner=owner, pk=pk, removed=False)

    def get(self, request, pk):
        return Response(BusinessSerializer(self.business(request.user, pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        business = self.business(lock_owner(request), pk)
        serializer = BusinessSerializer(business, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @transaction.atomic
    def delete(self, request, pk):
        business = self.business(lock_owner(request), pk)
        # Erase reusable details and retain the stable historical association and replay receipt.
        business.name = business.address = business.town = ""
        business.removed = True
        business.save(update_fields=["name", "address", "town", "removed"])
        return Response(status=204)


class AddressCollection(CustomerCollection):
    def get(self, request):
        addresses = SavedAddress.objects.filter(owner=request.user, removed=False).select_related("booking")
        return self.page(addresses.order_by("-is_default", "label", "pk"), AddressSerializer)

    @transaction.atomic
    def post(self, request):
        key = booking_key(request)
        owner = lock_owner(request)
        source = AddressSourceSerializer(data=request.data)
        source.is_valid(raise_exception=True)
        code = source.validated_data.get("booking_code")
        side = source.validated_data.get("booking_side", "")
        booking = owned_booking(owner, code) if code else None
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        signature = digest({"booking": code, "side": side, **serializer.validated_data})
        addresses = SavedAddress.objects.filter(owner=owner)
        existing = addresses.filter(request_key=key).first()
        if existing:
            if existing.request_digest != signature:
                return conflicting_request()
            return self.saved_response(existing)
        if booking:
            existing = addresses.filter(booking=booking, booking_side=side).first()
            if existing:
                if existing.request_digest != signature:
                    return Response({"detail": "This booking address was already saved. Edit it in My addresses."}, status=409)
                return self.saved_response(existing)
        if addresses.filter(removed=False).count() >= 100:
            raise ValidationError({"detail": "Delete an address before adding another. The limit is 100 saved addresses."})
        if serializer.validated_data.get("is_default"):
            addresses.filter(is_default=True).update(is_default=False)
        address = serializer.save(owner=owner, booking=booking, booking_side=side, request_key=key, request_digest=signature)
        return Response(AddressSerializer(address).data, status=201)

    @staticmethod
    def saved_response(address):
        if address.removed:
            return Response({"detail": "This saved address was deleted."}, status=410)
        return Response(AddressSerializer(address).data)


class AddressDetail(CustomerCollection):
    def address(self, owner, pk):
        return get_object_or_404(SavedAddress, owner=owner, pk=pk, removed=False)

    def get(self, request, pk):
        return Response(AddressSerializer(self.address(request.user, pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        owner = lock_owner(request)
        address = self.address(owner, pk)
        serializer = AddressSerializer(address, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.get("is_default"):
            SavedAddress.objects.filter(owner=owner, is_default=True).exclude(pk=pk).update(is_default=False)
        return Response(AddressSerializer(serializer.save()).data)

    @transaction.atomic
    def delete(self, request, pk):
        owner = lock_owner(request)
        address = self.address(owner, pk)
        # Retain the request receipt to prevent old retries recreating removed addresses.
        SavedAddress.objects.filter(pk=address.pk).update(
            removed=True, is_default=False, label="", contact_name="", phone="", address="",
            town="", region="", ghana_post_gps="", campus="", hall="", instructions="",
        )
        return Response(status=204)


class SupportInput(serializers.Serializer):
    subject = serializers.CharField(max_length=160)
    category = serializers.ChoiceField(choices=SupportRequest.Category.choices)
    message = serializers.CharField(max_length=4000)
    tracking_id = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate(self, values):
        if values["category"] in ("address_change", "cancellation") and not values.get("tracking_id"):
            raise ValidationError({"tracking_id": "Enter the tracking code of the booking this request concerns."})
        return values


class SupportSerializer(serializers.ModelSerializer):
    tracking_id = serializers.CharField(source="booking.tracking_id", default=None)
    status_display = serializers.CharField(source="get_status_display")

    class Meta:
        model = SupportRequest
        fields = ["reference", "subject", "category", "status", "status_display", "tracking_id", "created_at", "updated_at"]


class SupportDetailSerializer(SupportSerializer):
    class Meta(SupportSerializer.Meta):
        fields = SupportSerializer.Meta.fields + ["message"]


class SupportMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportMessage
        fields = ["id", "from_staff", "message", "created_at"]
        read_only_fields = ["id", "from_staff", "created_at"]


class SupportCollection(CustomerCollection):
    def get(self, request):
        tickets = SupportRequest.objects.filter(owner=request.user).select_related("booking").order_by("-updated_at", "-pk")
        return self.page(tickets, SupportSerializer)

    @transaction.atomic
    def post(self, request):
        key = booking_key(request)
        owner = lock_owner(request)
        serializer = SupportInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        signature = digest(values)
        tickets = SupportRequest.objects.filter(owner=owner)
        existing = tickets.filter(request_key=key).first()
        if existing:
            if existing.request_digest != signature:
                return conflicting_request()
            return Response(SupportDetailSerializer(existing).data)
        if tickets.filter(created_at__gte=timezone.now() - timedelta(hours=1)).count() >= 5:
            raise Throttled(wait=3600, detail="You can open up to five support requests per hour.")
        code = values.pop("tracking_id", "")
        booking = owned_booking(owner, code) if code else None
        ticket = tickets.create(owner=owner, booking=booking, request_key=key, request_digest=signature, **values)
        return Response(SupportDetailSerializer(ticket).data, status=201)


class SupportTicketView(CustomerCollection):
    def ticket(self, ref):
        return get_object_or_404(SupportRequest, owner=self.request.user, reference=ref)

    def get(self, request, ref):
        return Response(SupportDetailSerializer(self.ticket(ref)).data)


class SupportMessagesView(SupportTicketView):
    def get(self, request, ref):
        return self.page(self.ticket(ref).messages.order_by("-created_at", "-pk"), SupportMessageSerializer)

    @transaction.atomic
    def post(self, request, ref):
        key = booking_key(request)
        owner = lock_owner(request)
        ticket = self.ticket(ref)
        serializer = SupportMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        existing = ticket.messages.filter(request_key=key).first()
        if existing:
            if existing.message != serializer.validated_data["message"]:
                return conflicting_request()
            return Response(SupportMessageSerializer(existing).data)
        if SupportMessage.objects.filter(author=owner, from_staff=False, created_at__gte=timezone.now() - timedelta(hours=1)).count() >= 20:
            raise Throttled(wait=3600, detail="You can send up to twenty follow-ups per hour.")
        message = serializer.save(ticket=ticket, author=owner, request_key=key)
        ticket.save(update_fields=["updated_at"])
        return Response(SupportMessageSerializer(message).data, status=201)


class PublicSupportView(generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response(settings.CUSTOMER_SUPPORT_CHANNELS)
