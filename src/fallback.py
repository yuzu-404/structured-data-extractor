from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from json_repair import repair_json


def normalize_money(value: str | float | int) -> float:
    """Convert values like '$1,249.50' into 1249.50."""
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    if not cleaned:
        raise ValueError(f"Could not parse money value: {value!r}")
    return float(cleaned)


def normalize_date(value: str) -> str:
    """Convert common invoice date formats into ISO-8601 dates."""
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", value.strip(), flags=re.I)

    formats = (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%B %d, %Y",
        "%d %B, %Y",
        "%d of %B, %Y",
    )

    for date_format in formats:
        try:
            return datetime.strptime(cleaned, date_format).date().isoformat()
        except ValueError:
            continue

    raise ValueError(f"Could not parse date value: {value!r}")


def attempt_json_repair(payload: str) -> dict[str, Any]:
    """Repair malformed JSON before making one final validation attempt."""
    repaired = repair_json(payload)
    return json.loads(repaired)


def build_reflection_prompt(
    source_text: str,
    malformed_payload: str,
    validation_error: str,
) -> str:
    """Build a small, targeted correction prompt instead of resending everything."""
    context_window = source_text[:4_000]

    return f"""You are correcting an invoice extraction.

Source text:
{context_window}

Previous invalid JSON:
{malformed_payload}

Pydantic validation errors:
{validation_error}

Return only corrected JSON matching the requested invoice schema.
Do not invent values that are not supported by the source text.
"""


def write_to_dlq(
    source_text: str,
    error_log: list[str],
    filename: str = "dlq/failed_extractions.jsonl",
) -> Path:
    """Append a failed extraction to a local dead-letter queue audit file."""
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)

    record = {
        "source_text": source_text,
        "errors": error_log,
    }

    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")

    return path