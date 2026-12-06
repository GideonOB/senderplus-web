from contextlib import contextmanager
from unittest.mock import patch

from django.test import override_settings


@contextmanager
def mocked_storage():
    with override_settings(
        SUPABASE_URL="https://storage.example.test",
        SUPABASE_MEDIA_BUCKET="test-private",
        SUPABASE_STORAGE_SECRET_KEY="sb_secret_mock_only",
    ), patch("packages.private_media.Storage.upload") as upload, patch(
        "packages.private_media.Storage.signed_url", return_value="https://storage.example.test/test-signed-photo",
    ):
        yield upload
