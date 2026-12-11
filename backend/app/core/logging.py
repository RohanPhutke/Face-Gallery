import contextvars
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

gallery_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("gallery_id", default=None)
job_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("job_id", default=None)


class StructuredFormatter(logging.Formatter):
    """Formats log records as single-line JSON including gallery/job context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        gallery_id = getattr(record, "gallery_id", None) or gallery_id_ctx.get()
        job_id = getattr(record, "job_id", None) or job_id_ctx.get()
        if gallery_id:
            payload["gallery_id"] = gallery_id
        if job_id:
            payload["job_id"] = job_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging handler with structured JSON formatting."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredFormatter())

    root.handlers.clear()
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)
