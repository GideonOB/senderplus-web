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
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cloudinary",
    "cloudinary_storage",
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
MEDIA_URL = "/uploads/"
MEDIA_ROOT = os.path.join(BASE_DIR, "Uploads")

CLOUDINARY_STORAGE = {
    "CLOUD_NAME": os.getenv("CLOUDINARY_CLOUD_NAME", "").strip(),
    "API_KEY": os.getenv("CLOUDINARY_API_KEY", "").strip(),
    "API_SECRET": os.getenv("CLOUDINARY_API_SECRET", "").strip(),
}

USE_CLOUDINARY_STORAGE = all(CLOUDINARY_STORAGE.values())
if USE_CLOUDINARY_STORAGE:
    DEFAULT_FILE_STORAGE = "cloudinary_storage.storage.MediaCloudinaryStorage"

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
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.supabase_auth.SupabaseAuthentication",
        "accounts.supabase_auth.LegacyTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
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
