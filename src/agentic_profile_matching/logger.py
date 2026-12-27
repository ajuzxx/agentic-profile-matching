import json
from datetime import datetime, timezone

from agentic_profile_matching.config import LOG_DIR


def log_event(event: str, data: dict) -> None:

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    log_file = LOG_DIR / "agent.jsonl"

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "data": data,
    }

    with log_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")