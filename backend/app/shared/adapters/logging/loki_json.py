import json
import logging
import sys
from datetime import UTC, datetime

from app.shared.domain.pii_masker import scrub_pii_text


class PiiScrubbingJsonFormatter(logging.Formatter):
    """Structured JSON formatter for Loki/Promtail with automatic PII redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_pii_text(record.getMessage()),
        }
        for attr in ("request_id", "user_id", "action", "status_code", "latency_ms"):
            if hasattr(record, attr):
                payload[attr] = getattr(record, attr)
        if record.exc_info:
            payload["exception"] = scrub_pii_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_json_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(PiiScrubbingJsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
