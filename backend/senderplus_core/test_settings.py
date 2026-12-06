"""Use a nonpersistent cache so throttles don't leak across isolated test cases."""

from .settings import *

CACHES = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}
