from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable, Literal

from bs4 import BeautifulSoup
from openai import OpenAI
from pydantic import BaseModel, ValidationError
from pypdf import PdfReader

from src.fallback import build_reflection_prompt, attempt_json_repair, write_to_dlq
from src.schemas import InvoiceExtraction
from dotenv import load_dotenv

load_dotenv()

ExtractionProvider = Callable[[str], InvoiceExtraction | dict[str, Any] | str]


class ExtractionResult(BaseModel):
    validated_data: InvoiceExtraction | None = None
    attempts_used: int
    error_log: list[str]
    execution_status: Literal[
        "SUCCESS",
        "REPAIRED_VIA_REFLECTION",
        "DLQ_FAILED",
    ]


def extract_text_from_file(file_path: str | Path) -> str:
    """Read supported HTML or PDF documents into plain text."""
    path = Path(file_path)

    if path.suffix.lower() in {".html", ".htm"}:
        html = path.read_text(encoding="utf-8")
        return BeautifulSoup(html, "html.parser").get_text("\n", strip=True)

    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    raise ValueError("Only .html, .htm, and .pdf files are supported.")


class SchemaExtractor:
    """Extracts invoices with native structured outputs and safe fallbacks."""

    def __init__(
        self,
        provider: ExtractionProvider | None = None,
        model: str | None = None,
    ) -> None:
        self.provider = provider
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    def _initial_prompt(self, source_text: str) -> str:
        return f"""Extract one invoice from this document.

Return data that fits the InvoiceExtraction schema exactly:
- invoice_number, vendor_name, invoice_date
- line_items with description, quantity, unit_price, line_total
- subtotal, tax_amount, total_amount, currency

Rules:
- Use ISO-8601 for invoice_date: YYYY-MM-DD.
- Convert money strings such as "$1,249.50" into numbers.
- Do not invent missing information.
- Ensure each line_total equals quantity × unit_price.
- Ensure line items plus tax equal total_amount.

Document:
{source_text[:8_000]}
"""

    def _call_openai(self, prompt: str) -> InvoiceExtraction:
        """Use OpenAI native structured outputs with the Pydantic schema."""
        client = OpenAI()

        response = client.responses.parse(
            model=self.model,
            input=prompt,
            text_format=InvoiceExtraction,
        )

        if response.output_parsed is None:
            raise ValueError("The model returned no structured extraction.")

        return response.output_parsed

    def _call_provider(self, prompt: str) -> InvoiceExtraction | dict[str, Any] | str:
        if self.provider is not None:
            return self.provider(prompt)

        return self._call_openai(prompt)

    @staticmethod
    def _validate_payload(
        payload: InvoiceExtraction | dict[str, Any] | str,
    ) -> InvoiceExtraction:
        if isinstance(payload, InvoiceExtraction):
            return payload

        if isinstance(payload, str):
            return InvoiceExtraction.model_validate_json(payload)

        return InvoiceExtraction.model_validate(payload)

    @staticmethod
    def _payload_as_text(payload: Any) -> str:
        if isinstance(payload, str):
            return payload
        if isinstance(payload, BaseModel):
            return payload.model_dump_json()
        return json.dumps(payload)

    def extract_with_retry(
        self,
        raw_text: str,
        max_retries: int = 3,
    ) -> ExtractionResult:
        """
        Try structured extraction first, then reflection correction, then
        JSON repair and a dead-letter queue if recovery fails.
        """
        errors: list[str] = []
        last_payload: InvoiceExtraction | dict[str, Any] | str | None = None
        prompt = self._initial_prompt(raw_text)

        for attempt in range(1, max_retries + 1):
            try:
                last_payload = self._call_provider(prompt)
                invoice = self._validate_payload(last_payload)

                return ExtractionResult(
                    validated_data=invoice,
                    attempts_used=attempt,
                    error_log=errors,
                    execution_status=(
                        "SUCCESS" if attempt == 1 else "REPAIRED_VIA_REFLECTION"
                    ),
                )
            except (ValidationError, ValueError, json.JSONDecodeError) as error:
                errors.append(f"Attempt {attempt}: {error}")

                if last_payload is not None and attempt < max_retries:
                    prompt = build_reflection_prompt(
                        source_text=raw_text,
                        malformed_payload=self._payload_as_text(last_payload),
                        validation_error=str(error),
                    )

        # One final local heuristic repair when the last model response was text.
        if isinstance(last_payload, str):
            try:
                repaired_payload = attempt_json_repair(last_payload)
                invoice = self._validate_payload(repaired_payload)

                return ExtractionResult(
                    validated_data=invoice,
                    attempts_used=max_retries,
                    error_log=errors + ["Recovered with json_repair."],
                    execution_status="REPAIRED_VIA_REFLECTION",
                )
            except (ValidationError, ValueError, json.JSONDecodeError) as error:
                errors.append(f"Heuristic repair failed: {error}")

        write_to_dlq(raw_text, errors)

        return ExtractionResult(
            validated_data=None,
            attempts_used=max_retries,
            error_log=errors,
            execution_status="DLQ_FAILED",
        )