"""Vercel entrypoint. Demo only: SQLite lives in /tmp, so it is rebuilt and reseeded on cold start."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "papertrail.settings")
os.environ["DATABASE_PATH"] = "/tmp/papertrail.sqlite3"
os.environ.setdefault("DJANGO_DEBUG", "0")

from django.core.management import call_command  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402

app = get_wsgi_application()
if not os.path.exists(os.environ["DATABASE_PATH"]):
    call_command("migrate", verbosity=0)
    call_command("seed_demo")
