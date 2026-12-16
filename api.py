"""Compatibility entrypoint. The live app lives in backend.main."""

from backend.main import app, QueryPayload, chat

__all__ = ["app", "QueryPayload", "chat"]
