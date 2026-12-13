"""
Django settings for senderplus_core project.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

try:
    import dj_database_url
except ImportError:  # pragma: no cover
    dj_database_url = None

# Load environment variables from .env before accessing os.getenv()
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def normalize_host(value: str) -> str:
    candidate = value.strip()
    if "://" in candidate:
        parsed = urlsplit(candidate)
        candidate = parsed.netloc or parsed.path
    candidate = candidate.split("/")[0].strip().rstrip(".")
    return candidate


def env_hosts(name: str, default: str = "") -> list[str]:
    return [normalized for item in env_list(name, default) if (normalized := normalize_host(item))]


def normalize_origin(value: str) -> str:
    candidate = value.strip().rstrip("/")
    if "://" not in candidate:
        return candidate

    parsed = urlsplit(candidate)
    origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    return origin


def env_origins(name: str, default: str = "") -> list[str]:
    return [normalized for item in env_list(name, default) if (normalized := normalize_origin(item))]


SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY environment variable must be set.")

DEBUG = env_bool("DEBUG", False)

ALLOWED_HOSTS = env_hosts("ALLOWED_HOSTS")
if not DEBUG and not ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        "ALLOWED_HOSTS must be set when DEBUG is False."
    )

INSTALLED_APPS = [
    "drivers",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "accounts",
    "packages",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "senderplus_core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "senderplus_core.wsgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL and dj_database_url:
    DATABASES = {
        "default": dj_database_url.parse(DATABASE_URL, conn_max_age=600, ssl_require=True)
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@senderplus.app")

SUPABASE_AUTH_ENABLED = env_bool("SUPABASE_AUTH_ENABLED", False)
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
if SUPABASE_AUTH_ENABLED:
    supabase_origin = urlsplit(SUPABASE_URL)
    if (supabase_origin.scheme != "https" or not supabase_origin.hostname
            or supabase_origin.username or supabase_origin.password
            or supabase_origin.path or supabase_origin.query or supabase_origin.fragment
            or not SUPABASE_PUBLISHABLE_KEY.startswith("sb_publishable_")):
        raise ImproperlyConfigured(
            "Supabase auth requires an HTTPS SUPABASE_URL origin and SUPABASE_PUBLISHABLE_KEY."
        )

REST_FRAMEWORK = {
    "NUM_PROXIES": int(os.getenv("TRUSTED_PROXY_COUNT", "0")),
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.supabase_auth.SupabaseAuthentication",
        "accounts.supabase_auth.LegacyTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "booking": "30/hour", "profile_media": "20/hour", "media_read": "240/hour",
        "tracking": "360/hour",
    },
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW_ALL_ORIGINS", False)
CORS_ALLOWED_ORIGINS = env_origins("CORS_ALLOWED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env_origins("CSRF_TRUSTED_ORIGINS")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)

# Leave empty until the operating areas have been confirmed.
BOOKING_SUPPORTED_AREAS = {area.casefold() for area in env_list("BOOKING_SUPPORTED_AREAS")}

CUSTOMER_SUPPORT_CHANNELS = {
    field: value
    for field in ("phone", "email", "hours")
    if (value := os.getenv(f"CUSTOMER_SUPPORT_{field.upper()}", "").strip())
}

# Storage uses the same project origin as Auth. Credentials are server-only.
SUPABASE_STORAGE_SECRET_KEY = os.getenv("SUPABASE_STORAGE_SECRET_KEY", "").strip()
SUPABASE_MEDIA_BUCKET = os.getenv("SUPABASE_MEDIA_BUCKET", "").strip()
MEDIA_MAX_INPUT_BYTES = int(os.getenv("MEDIA_MAX_INPUT_BYTES", str(10 * 1024 * 1024)))
MEDIA_MAX_PIXELS = int(os.getenv("MEDIA_MAX_PIXELS", "32000000"))
MEDIA_MAX_EDGE = int(os.getenv("MEDIA_MAX_EDGE", "10000"))
MEDIA_OUTPUT_EDGE = int(os.getenv("MEDIA_OUTPUT_EDGE", "2048"))
MEDIA_MAX_OUTPUT_BYTES = int(os.getenv("MEDIA_MAX_OUTPUT_BYTES", str(2 * 1024 * 1024)))
MEDIA_INPUT_FORMATS = tuple(env_list("MEDIA_INPUT_FORMATS", "JPEG,PNG,WEBP,GIF"))
MEDIA_SIGNED_TTL = max(30, min(300, int(os.getenv("MEDIA_SIGNED_TTL", "120"))))

# Separate from Django legacy-auth mail and Supabase Auth SMTP.
BOOKING_EMAIL_HOST = os.getenv("BOOKING_EMAIL_HOST", "").strip()
BOOKING_EMAIL_PORT = int(os.getenv("BOOKING_EMAIL_PORT", "587"))
BOOKING_EMAIL_USER = os.getenv("BOOKING_EMAIL_USER", "").strip()
BOOKING_EMAIL_PASSWORD = os.getenv("BOOKING_EMAIL_PASSWORD", "")
BOOKING_EMAIL_FROM = os.getenv("BOOKING_EMAIL_FROM", "").strip()
CUSTOMER_WEB_ORIGIN = os.getenv("CUSTOMER_WEB_ORIGIN", "").strip()

DRIVER_TEST_ZONES = DEBUG and env_bool("DRIVER_TEST_ZONES", False)

# Pilot policy. The shared and workload safety ceilings are enforced in code.
DRIVER_OFFER_SECONDS = 150
DRIVER_SHARED_LIMIT = 5
DRIVER_LOCATION_SECONDS = 180
DRIVER_ACCURACY_METRES = 75
DRIVER_RADIUS_KM = 15
DRIVER_MAX_BATCHES = 8
DRIVER_ACTIVE_LIMIT = 1
DRIVER_SHARE_PERCENT = 65
DRIVER_REFRESH_SECONDS = 20

DRIVER_APPROACH_TTL_SECONDS = 900
DRIVER_ORIGIN_TOLERANCE_M = 50
DRIVER_RANGE_RESERVE_KM = 2
DRIVER_APPROACH_FACTOR = 1.5
DRIVER_MATCH_BATCH = 64
DRIVER_CORRIDOR_METRES = 45
DRIVER_NAV_ACCURACY_METRES = 30
DRIVER_NAV_MAX_SPEED_MPS = 40
DRIVER_NAV_TTL_SECONDS = 7200
DRIVER_NAV_MAX_SEGMENT_M = 8000
