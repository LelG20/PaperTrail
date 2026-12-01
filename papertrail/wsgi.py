import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "papertrail.settings")
if os.environ.get("VERCEL"):
    # Demo only: the filesystem is read-only except /tmp, so build and seed SQLite there on cold start.
    os.environ.setdefault("DATABASE_PATH", "/tmp/papertrail.sqlite3")
    os.environ.setdefault("DJANGO_DEBUG", "0")

application = get_wsgi_application()

if os.environ.get("VERCEL") and not os.path.exists(os.environ["DATABASE_PATH"]):
    from django.core.management import call_command
    call_command("migrate", verbosity=0)
    call_command("seed_demo")
