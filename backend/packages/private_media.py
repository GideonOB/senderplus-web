"""Backend-mediated Storage access. Never attach a client-supplied object key."""

import io
import json
import re
from struct import error as StructError
from dataclasses import dataclass, field as dataclass_field
from urllib.error import URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import APIException, ValidationError

from .models import PrivateMedia

BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}\Z")
PATH_PATTERN = re.compile(r"(?:parcel|profile|proof)/[a-f0-9]{32}\.jpg\Z")


class StorageUnavailable(APIException):
    status_code = 503
    default_detail = {
        "detail": "Private photo storage is unavailable. Try again later.",
        "code": "photo_storage_unavailable",
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Storage:
    origin: str
    key: str = dataclass_field(repr=False)

    @classmethod
    def configured(cls):
        origin = settings.SUPABASE_URL
        url = urlsplit(origin)
        key = settings.SUPABASE_STORAGE_SECRET_KEY
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or url.path or url.query or url.fragment or not key.startswith("sb_secret_")
                or not BUCKET_PATTERN.fullmatch(settings.SUPABASE_MEDIA_BUCKET)):
            raise StorageUnavailable()
        return cls(origin, key)

    def request(self, method, path, body=None, content_type="application/json"):
        headers = {"apikey": self.key, "Content-Type": content_type}
        if method == "POST" and content_type == "image/jpeg":
            headers.update({"x-upsert": "false", "cache-control": "private, no-store, max-age=0", "x-robots-tag": "noindex"})
        request = Request(self.origin + "/storage/v1" + path, data=body, method=method, headers=headers)
        try:
            with build_opener(NoRedirect()).open(request, timeout=10) as response:
                return response.read(32768)
        except (URLError, OSError):
            raise StorageUnavailable() from None

    def target(self, media):
        if not BUCKET_PATTERN.fullmatch(media.bucket) or not PATH_PATTERN.fullmatch(media.path):
            raise StorageUnavailable()
        return f"/{quote(media.bucket, safe='')}/{quote(media.path)}"

    def upload(self, media, content):
        self.request("POST", "/object" + self.target(media), content, "image/jpeg")

    def signed_url(self, media):
        target = self.target(media)
        data = self.request(
            "POST", "/object/sign" + target,
            json.dumps({"expiresIn": settings.MEDIA_SIGNED_TTL}).encode(),
        )
        try:
            path = json.loads(data)["signedURL"]
            parsed = urlsplit(path)
            if (parsed.scheme or parsed.netloc or parsed.fragment
                    or parsed.path != "/object/sign" + target or not parsed.query.startswith("token=")):
                raise ValueError()
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise StorageUnavailable() from None
        return self.origin + "/storage/v1" + path

    def delete(self, media):
        self.target(media)
        self.request("DELETE", "/object/" + media.bucket, json.dumps({"prefixes": [media.path]}).encode())


def process_image(upload, field):
    if upload.size > settings.MEDIA_MAX_INPUT_BYTES:
        raise ValidationError({field: f"Choose a photo no larger than {settings.MEDIA_MAX_INPUT_BYTES / 1048576:g} MB."})
    formats = set(settings.MEDIA_INPUT_FORMATS) & {"JPEG", "PNG", "WEBP", "GIF"}
    try:
        upload.seek(0)
        with Image.open(upload, formats=sorted(formats)) as image:
            width, height = image.size
            if max(width, height) > settings.MEDIA_MAX_EDGE or width * height > settings.MEDIA_MAX_PIXELS:
                raise ValidationError({field: "This photo has too many pixels. Resize it and try again."})
            if getattr(image, "is_animated", False):
                raise ValidationError({field: "Choose a still photo."})
            image.verify()
        upload.seek(0)
        with Image.open(upload, formats=sorted(formats)) as source:
            if source.format == "JPEG":
                source.draft("RGB", (settings.MEDIA_OUTPUT_EDGE, settings.MEDIA_OUTPUT_EDGE))
            image = ImageOps.exif_transpose(source).convert("RGBA")
            image.thumbnail((settings.MEDIA_OUTPUT_EDGE, settings.MEDIA_OUTPUT_EDGE), Image.Resampling.LANCZOS)
            # A fresh canvas drops EXIF, GPS, ICC and other input metadata.
            canvas = Image.new("RGB", image.size, "white")
            canvas.paste(image, mask=image.getchannel("A"))
            for quality in (84, 70, 55):
                output = io.BytesIO()
                canvas.save(output, "JPEG", quality=quality, optimize=True)
                if output.tell() <= settings.MEDIA_MAX_OUTPUT_BYTES:
                    return output.getvalue()
            raise ValidationError({field: "The processed photo is too large. Resize it and try again."})
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValidationError({field: "This photo has too many pixels. Resize it and try again."}) from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, StructError):
        raise ValidationError({field: "Choose a valid JPEG, PNG, WebP or still GIF. Export HEIC photos as JPEG."}) from None
    finally:
        upload.seek(0)


def stage_photo(owner, purpose, upload, field):
    storage = Storage.configured()
    content = process_image(upload, field)
    media = PrivateMedia.objects.create(
        owner=owner, purpose=purpose, bucket=settings.SUPABASE_MEDIA_BUCKET,
        path=f"{purpose}/{uuid4().hex}.jpg", content_type="image/jpeg", byte_size=len(content),
    )
    return storage, media.pk, content


def attach_photo(staged, owner, purpose):
    """Called inside the attachment transaction; the pending row predates it."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Attaching photos requires a transaction.")
    storage, pk, content = staged
    media = PrivateMedia.objects.select_for_update().get(
        pk=pk, owner=owner, purpose=purpose, state=PrivateMedia.State.PENDING,
    )
    storage.upload(media, content)
    media.state = PrivateMedia.State.ATTACHED
    media.save(update_fields=["state", "updated_at"])
    return media


def photo_state(record, legacy_field):
    if record.private_photo_id:
        return "available"
    return "unavailable" if getattr(record, legacy_field) else "none"
