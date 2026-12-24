"""ASGI entry point kept at the repository root for ``uvicorn main:app``."""

from devhub.main import app  # noqa: F401

__all__ = ["app"]
