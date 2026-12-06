# AI Prompt Log and Engineering Audit

## Initial AI Prompt

> Build a Python 3.11 invoice extraction pipeline that reads messy HTML or PDF invoices, uses native structured output to return a Pydantic v2 `InvoiceExtraction` model, validates field types and invoice math, retries with validation errors when extraction fails, repairs malformed JSON when possible, and routes unrecoverable inputs to a dead-letter queue. Include unit tests and a Streamlit UI.

## AI-Generated Baseline: Audit Findings

### 1. Pydantic v1 syntax risk

A common generated baseline used `@validator` and `.dict()`, which are Pydantic v1 patterns. This project uses Pydantic v2:

- `@field_validator` validates individual fields.
- `@model_validator(mode="after")` validates line-item math and invoice-level totals.
- `.model_dump()` serializes validated output.

This prevents deprecated API usage and makes the nested schema validation explicit.

### 2. Raw JSON or prompt-only output is not enough

A prompt such as “return invoice JSON” does not guarantee valid types, required fields, or valid JSON. The extractor uses OpenAI native structured outputs with the `InvoiceExtraction` Pydantic model as the required output format. Pydantic remains the validation gate for cross-field rules that JSON shape alone cannot guarantee.

### 3. Retry context and token bloat

A naive retry loop can resend an entire multi-page document with every error, increasing cost and making correction less focused. The reflection prompt uses:

- a bounded source-text window
- the previous malformed payload
- the exact Pydantic validation error

This gives the model targeted feedback while limiting unnecessary prompt growth.

### 4. Silent partial failures

A weak fallback could swallow validation errors and return an incomplete object containing `None` values. This project does not label incomplete data as successful. If validation, retry, and JSON repair all fail, it records the raw input and error log in `dlq/failed_extractions.jsonl` with the `DLQ_FAILED` status.

### 5. Date and currency normalization

Invoices often contain values such as `$1,249.50` or dates like `12th of October, 2026`. `normalize_money` and `normalize_date` demonstrate deterministic preprocessing for these common formats before data reaches a database or downstream service.

## Verification Performed

```bash
uv run pytest -v