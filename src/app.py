from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extractor import SchemaExtractor, extract_text_from_file


def valid_demo_payload() -> dict:
    return {
        "invoice_number": "INV-2026-1042",
        "vendor_name": "Northwind Office Supplies",
        "invoice_date": "2026-10-12",
        "line_items": [
            {
                "description": "Ergonomic Keyboard",
                "quantity": 2,
                "unit_price": 89.50,
                "line_total": 179.00,
            },
            {
                "description": "USB-C Docking Station",
                "quantity": 1,
                "unit_price": 249.99,
                "line_total": 249.99,
            },
            {
                "description": "Monitor Arm",
                "quantity": 3,
                "unit_price": 124.50,
                "line_total": 373.50,
            },
        ],
        "subtotal": 802.49,
        "tax_amount": 82.26,
        "total_amount": 884.75,
        "currency": "USD",
    }


def create_demo_provider(mode: str):
    """Offline provider for a reliable, no-cost presentation demo."""
    calls = 0

    def provider(prompt: str):
        nonlocal calls
        calls += 1

        if mode == "Unrecoverable → DLQ":
            return "invoice might be somewhere in this unreadable text"

        if mode == "Reflection recovery" and calls == 1:
            invalid = valid_demo_payload()
            invalid["invoice_date"] = "12th of October, 2026"
            invalid["total_amount"] = 900.00
            return invalid

        return valid_demo_payload()

    return provider


def get_uploaded_text(uploaded_file) -> str:
    suffix = Path(uploaded_file.name).suffix

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
        temp_file.write(uploaded_file.getvalue())
        temp_path = Path(temp_file.name)

    try:
        return extract_text_from_file(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


st.set_page_config(page_title="SchemaExtractor", page_icon="📄", layout="wide")

st.title("SchemaExtractor")
st.caption("Resilient unstructured invoice extraction with Pydantic validation.")

with st.sidebar:
    st.header("Demo controls")
    mode = st.selectbox(
        "Extraction scenario",
        ["Normal success", "Reflection recovery", "Unrecoverable → DLQ"],
    )
    enable_reflection = st.toggle("Enable reflection self-correction", value=True)
    use_openai = st.toggle("Use OpenAI Structured Outputs", value=False)

uploaded_file = st.file_uploader(
    "Upload a messy invoice document",
    type=["html", "htm", "pdf"],
)

if uploaded_file is None:
    st.info("Upload `samples/invoice_messy.html` to begin.")
else:
    raw_text = get_uploaded_text(uploaded_file)

    left, right = st.columns(2)

    with left:
        st.subheader("Raw document text")
        st.text_area("Extracted input", raw_text, height=450, disabled=True)

    if st.button("Extract and validate invoice", type="primary"):
        if use_openai:
            extractor = SchemaExtractor()
        else:
            extractor = SchemaExtractor(provider=create_demo_provider(mode))

        max_retries = 3 if enable_reflection else 1
        result = extractor.extract_with_retry(raw_text, max_retries=max_retries)

        with right:
            st.subheader("Validated structured output")

            if result.validated_data is not None:
                st.success(
                    f"{result.execution_status} — "
                    f"completed in {result.attempts_used} attempt(s)"
                )
                st.json(result.validated_data.model_dump(mode="json"))

                invoice = result.validated_data
                calculated = sum(item.line_total for item in invoice.line_items) + invoice.tax_amount

                if abs(calculated - invoice.total_amount) <= 0.02:
                    st.success(
                        f"✓ Reconciliation passed: ${calculated:.2f} matches "
                        f"invoice total ${invoice.total_amount:.2f}"
                    )
            else:
                st.error("DLQ_FAILED — the payload was recorded for human review.")
                st.code("dlq/failed_extractions.jsonl", language=None)

            with st.expander("Audit log and validation errors", expanded=True):
                if result.error_log:
                    for error in result.error_log:
                        st.warning(error)
                else:
                    st.write("No validation errors. The first extraction passed.")

    st.divider()
    st.subheader("Architecture")
    st.code(
        "Document → Structured Output → Pydantic Validation → "
        "Reflection Retry → json_repair → DLQ",
        language=None,
    )