import io
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import CustomerProfile

from .media_test_support import mocked_storage
from .models import Package, PrivateMedia
from .private_media import Storage, StorageUnavailable, process_image
from .test_bookings import PAYLOAD, post

User = get_user_model()


def sample(orientation=None):
    output = io.BytesIO()
    image = Image.new("RGB", (400, 200), "blue")
    exif = Image.Exif()
    if orientation:
        exif[274] = orientation
        exif[315] = "Image owner"
    image.save(output, "JPEG", exif=exif)
    return SimpleUploadedFile("parcel.jpg", output.getvalue(), content_type="image/jpeg")


class PrivateMediaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("photo-owner")
        self.profile = CustomerProfile.objects.create(user=self.user, phone_number="", address="")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    @override_settings(MEDIA_OUTPUT_EDGE=100)
    def test_actual_image_rotated_scaled_and_stripped(self):
        photo = sample(6)
        photo.content_type = "text/plain"
        data = process_image(photo, "photo")
        with Image.open(io.BytesIO(data)) as result:
            self.assertEqual(result.format, "JPEG")
            self.assertEqual(result.size, (50, 100))
            self.assertFalse(result.getexif())

    def test_invalid_oversize_and_unconfigured_storage(self):
        with self.assertRaisesMessage(ValidationError, "valid JPEG"):
            process_image(SimpleUploadedFile("x.jpg", b"bad", content_type="image/jpeg"), "photo")
        with override_settings(MEDIA_MAX_PIXELS=1000):
            with self.assertRaisesMessage(ValidationError, "too many pixels"):
                process_image(sample(), "photo")
        with override_settings(MEDIA_MAX_INPUT_BYTES=20):
            with self.assertRaisesMessage(ValidationError, "no larger"):
                process_image(sample(), "photo")
        with override_settings(SUPABASE_MEDIA_BUCKET="", SUPABASE_STORAGE_SECRET_KEY=""):
            result = post(self.client, uuid4(), PAYLOAD | {"photo": sample()})
            self.assertEqual(result.status_code, 503)
        self.assertFalse(Package.objects.exists())

    def test_multipart_limit_rejects_before_staging(self):
        with mocked_storage() as upload, override_settings(MEDIA_MAX_INPUT_BYTES=64):
            result = post(self.client, uuid4(), PAYLOAD | {"photo": sample()})
            self.assertEqual(result.status_code, 413, result.data)
            upload.assert_not_called()
            self.assertFalse(PrivateMedia.objects.exists())

    def test_profile_replace_failure_remove_and_cleanup(self):
        path = "/auth/profile/photo"
        with mocked_storage() as upload:
            self.assertEqual(self.client.post(path, {"profile_picture": sample()}, format="multipart").status_code, 200)
            self.profile.refresh_from_db()
            original = self.profile.private_photo
            self.assertEqual(original.owner, self.user)
            self.assertEqual(original.purpose, PrivateMedia.Purpose.PROFILE)
            response = self.client.get(path)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("url", response.data)
            self.assertIsNone(self.client.get("/auth/profile").data["profile_picture"])
            upload.side_effect = StorageUnavailable()
            self.assertEqual(self.client.post(path, {"profile_picture": sample()}, format="multipart").status_code, 503)
            self.profile.refresh_from_db()
            self.assertEqual(self.profile.private_photo, original)
            upload.side_effect = None
            self.assertEqual(self.client.post(path, {"profile_picture": sample(6)}, format="multipart").status_code, 200)
            self.profile.refresh_from_db()
            active = self.profile.private_photo
            self.assertNotEqual(original, active)
            PrivateMedia.objects.update(updated_at=timezone.now() - timedelta(days=2))
            with patch("packages.private_media.Storage.delete") as delete:
                call_command("cleanup_private_media", stdout=io.StringIO())
                delete.assert_not_called()
                call_command("cleanup_private_media", "--apply", stdout=io.StringIO())
                self.assertEqual(delete.call_count, 2)
                self.assertEqual(list(PrivateMedia.objects.all()), [active])
                self.assertEqual(self.client.delete(path).status_code, 204)
                self.assertEqual(self.client.get(path).status_code, 404)
                call_command("cleanup_private_media", "--apply", stdout=io.StringIO())
                self.assertTrue(PrivateMedia.objects.filter(pk=active.pk).exists(), "detachment resets the cleanup grace")
        self.assertEqual(APIClient().get(path).status_code, 401)

    def test_only_owned_matching_purpose_and_generated_path(self):
        other = User.objects.create_user("foreign")
        with mocked_storage() as upload:
            response = post(self.client, uuid4(), PAYLOAD | {"photo": sample()})
            self.assertEqual(response.status_code, 200, response.data)
            package = Package.objects.get()
            self.assertRegex(package.tracking_id, r"^[0-9a-f]{32}$")
            self.assertRegex(package.private_photo.path, r"^parcel/[0-9a-f]{32}\.jpg$")
            url = f"/deliveries/{package.tracking_id}/photo"
            self.client.force_authenticate(other)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(APIClient().get(url).status_code, 401)
            spoof = post(self.client, uuid4(), PAYLOAD | {"photo": package.private_photo.path})
            self.assertEqual(spoof.status_code, 400)
            self.assertEqual(upload.call_count, 1)
            PrivateMedia.objects.filter(pk=package.private_photo_id).update(purpose="profile")
            self.client.force_authenticate(self.user)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertNotIn("photo_state", self.client.get(f"/track/{package.tracking_id}").data)

    def test_historical_values_do_not_leak_or_resolve(self):
        with mocked_storage():
            response = post(self.client, uuid4(), PAYLOAD)
            package = Package.objects.get()
            Package.objects.filter(pk=package.pk).update(photo="package_photos/historical.jpg")
            CustomerProfile.objects.filter(pk=self.profile.pk).update(profile_picture="profiles/historical.jpg")
            detail = self.client.get(f'/deliveries/{response.data["tracking_id"]}')
            self.assertEqual(detail.data["photo_state"], "unavailable")
            self.assertNotIn("historical.jpg", detail.content.decode())
            self.assertEqual(self.client.get("/auth/profile").data["profile_photo_state"], "unavailable")

    @override_settings(MEDIA_SIGNED_TTL=120)
    def test_storage_signing_accepts_only_expected_origin_and_object(self):
        media = PrivateMedia(bucket="test-private", path=f"parcel/{uuid4().hex}.jpg")
        storage = Storage("https://storage.example.test", "sb_secret_mock")
        path = f"/object/sign/{media.bucket}/{media.path}"
        with patch.object(Storage, "request", return_value=f'{{"signedURL":"{path}?token=opaque"}}'.encode()) as request:
            self.assertEqual(storage.signed_url(media), f"https://storage.example.test/storage/v1{path}?token=opaque")
            request.assert_called_once_with("POST", path, b'{"expiresIn": 120}')
        with patch.object(Storage, "request", return_value=b'{"signedURL":"https://other.example.test/private"}'):
            with self.assertRaises(StorageUnavailable):
                storage.signed_url(media)


class PartialMediaFailureTests(TransactionTestCase):
    def test_upload_can_succeed_before_transaction_rolls_back(self):
        owner = User.objects.create_user("partial")
        client = APIClient()
        client.force_authenticate(owner)
        key = uuid4()
        with mocked_storage() as upload, patch("packages.views.enqueue_confirmation", side_effect=RuntimeError("test finalization failure")):
            with self.assertRaises(RuntimeError):
                post(client, key, PAYLOAD | {"photo": sample()})
            self.assertEqual(upload.call_count, 1)
        self.assertFalse(Package.objects.exists())
        self.assertEqual(PrivateMedia.objects.get().state, PrivateMedia.State.PENDING)
        with mocked_storage() as upload:
            result = post(client, key, PAYLOAD | {"photo": sample()})
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(upload.call_count, 1)
        self.assertEqual(Package.objects.count(), 1)
