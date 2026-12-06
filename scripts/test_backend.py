"""Run all existing Django API tests against an isolated local test database."""

import os
from pathlib import Path
import subprocess
import sys


backend = Path(__file__).resolve().parents[1] / "backend"
env = {
    **os.environ,
    "SECRET_KEY": "senderplus-local-tests-only",
    "DEBUG": "true",
    "DATABASE_URL": "",
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    "SUPABASE_STORAGE_SECRET_KEY": "",
    "SUPABASE_MEDIA_BUCKET": "",
    "SUPABASE_AUTH_ENABLED": "false",
    "SUPABASE_URL": "",
    "SUPABASE_PUBLISHABLE_KEY": "",
}

result = subprocess.run(
    [sys.executable, "manage.py", "test", "--settings=senderplus_core.test_settings", "-v", "1"],
    cwd=backend,
    env=env,
    check=False,
)
sys.exit(result.returncode)
