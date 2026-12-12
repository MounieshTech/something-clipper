"""Entry point for gunicorn: `gunicorn backend.wsgi:app`."""
from clipper.config import load_env

load_env()  # picks up a .env file if one is present; real environment variables still win

from backend.app import create_app  # noqa: E402

app = create_app()
