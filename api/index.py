import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("VERCEL", "1")

from papertrail.wsgi import application as app  # noqa: E402,F401
