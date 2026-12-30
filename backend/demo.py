"""Compatibility ASGI entrypoint re-exporting the full FastAPI application (including /api/v1/*)."""

from .main import app

__all__ = ["app"]
