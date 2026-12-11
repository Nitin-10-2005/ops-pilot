"""Structured operator logs without data rows or configuration secrets."""
import json
import sys
from datetime import UTC, datetime


def emit(event: str, **fields) -> None:
    print(json.dumps({"event": event, "timestamp": datetime.now(UTC).isoformat(), **fields}),
          file=sys.stderr, flush=True)
