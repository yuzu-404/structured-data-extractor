# SchemaExtractor

A resilient invoice-extraction application that converts messy HTML or PDF documents into validated Pydantic v2 records.

## What it does

- Reads HTML and PDF invoice documents
- Extracts nested invoice fields into a strict Pydantic schema
- Validates line-item math and the final invoice total
- Uses a reflection retry when validation fails
- Attempts JSON repair for malformed output
- Routes unrecoverable inputs to a local dead-letter queue (DLQ)
- Includes a Streamlit demo UI and automated tests

## Architecture

```mermaid
flowchart TD
    A[Messy PDF or HTML] --> B[Text extraction]
    B --> C[Constrained structured output]
    C --> D[Pydantic validation]
    D -->|Valid| E[Validated JSON in UI]
    D -->|Invalid| F[Reflection retry]
    F --> D
    F -->|Still invalid| G[JSON repair]
    G -->|Failure| H[DLQ audit log]
```

## Project structure

```text
structured-data-extractor/
├── samples/
│   └── invoice_messy.html
├── src/
│   ├── schemas.py
│   ├── extractor.py
│   ├── fallback.py
│   └── app.py
├── tests/
│   ├── test_extraction.py
│   └── test_fallbacks.py
├── ai_prompt_log.md
├── pyproject.toml
└── README.md
```

## Schema validation

`InvoiceExtraction` contains:

- invoice number, vendor name, invoice date, and currency
- nested `LineItem` records
- positive quantity and price constraints
- line-item validation: `quantity × unit_price = line_total`
- invoice reconciliation: `sum(line totals) + tax_amount = total_amount`

## Setup

```bash
uv sync
```

To use OpenAI Structured Outputs, create a `.env` file:

```text
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4o-mini
```

The default Streamlit demonstration mode does not require an API key.

## Run the app

```bash
uv run streamlit run src/app.py
```

Upload `samples/invoice_messy.html`, then try these three modes:

1. **Normal success** — valid extraction on the first attempt.
2. **Reflection recovery** — an invalid date and total are corrected on attempt two.
3. **Unrecoverable → DLQ** — invalid data is safely recorded in `dlq/failed_extractions.jsonl`.

## Run tests

```bash
uv run pytest -v
```

The test suite verifies schema constraints, invoice reconciliation, date and money normalization, reflection recovery, and DLQ routing.

## AI audit

See [ai_prompt_log.md](ai_prompt_log.md) for the initial AI prompt, implementation audit, and verification notes.

**Live demo:** https://yuzu-schema-extractor.streamlit.app