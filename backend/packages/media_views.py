from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import permissions
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import CustomerProfile

from .models import Package, PrivateMedia
from .photo_parser import BoundedPhotoParser
from .private_media import Storage, attach_photo, stage_photo


def grant_photo(record, owner, purpose):
    if not record.private_photo_id:
        raise NotFound("This photo is unavailable.")
    media = record.private_photo
    if media.owner_id != owner.pk or media.purpose != purpose or media.state != PrivateMedia.State.ATTACHED:
        raise NotFound("This photo is unavailable.")
    return Response({"url": Storage.configured().signed_url(media)})


@method_decorator(never_cache, name="dispatch")
class ParcelPhotoView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "media_read"

    def get(self, request, tracking_id):
        package = get_object_or_404(
            Package.objects.select_related("private_photo"), booked_by=request.user, tracking_id=tracking_id,
        )
        return grant_photo(package, request.user, PrivateMedia.Purpose.PARCEL)


@method_decorator(never_cache, name="dispatch")
class ProfilePhotoView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [FormParser, BoundedPhotoParser]
    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        self.throttle_scope = "media_read" if self.request.method == "GET" else "profile_media"
        return super().get_throttles()

    def get(self, request):
        profile = get_object_or_404(CustomerProfile.objects.select_related("private_photo"), user=request.user)
        return grant_photo(profile, request.user, PrivateMedia.Purpose.PROFILE)

    def post(self, request):
        photos = request.FILES.getlist("profile_picture")
        if len(photos) != 1:
            raise ValidationError({"profile_picture": "Choose one photo file."})
        if not CustomerProfile.objects.filter(user=request.user).exists():
            raise NotFound("Open your profile before adding a photo.")
        staged = stage_photo(request.user, PrivateMedia.Purpose.PROFILE, photos[0], "profile_picture")
        with transaction.atomic():
            profile = get_object_or_404(CustomerProfile.objects.select_for_update(), user=request.user)
            previous = profile.private_photo_id
            profile.private_photo = attach_photo(staged, request.user, PrivateMedia.Purpose.PROFILE)
            profile.save(update_fields=["private_photo", "updated_at"])
            PrivateMedia.objects.filter(pk=previous).update(updated_at=timezone.now())
        return Response({"profile_photo_state": "available"})

    def delete(self, request):
        with transaction.atomic():
            profile = get_object_or_404(CustomerProfile.objects.select_for_update(), user=request.user)
            previous = profile.private_photo_id
            profile.private_photo = None
            profile.profile_picture = None
            profile.save(update_fields=["private_photo", "profile_picture", "updated_at"])
            PrivateMedia.objects.filter(pk=previous).update(updated_at=timezone.now())
        return Response(status=204)


class MediaPolicyView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from django.conf import settings
        return Response({
            "max_input_bytes": settings.MEDIA_MAX_INPUT_BYTES,
            "formats": [name for name in settings.MEDIA_INPUT_FORMATS if name in ("JPEG", "PNG", "WEBP", "GIF")],
        })
