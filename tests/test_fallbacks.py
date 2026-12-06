from src.extractor import SchemaExtractor
from src.fallback import normalize_date, normalize_money


def valid_payload() -> dict:
    return {
        "invoice_number": "INV-2026-1042",
        "vendor_name": "Northwind Office Supplies",
        "invoice_date": "2026-10-12",
        "line_items": [
            {
                "description": "Keyboard",
                "quantity": 2,
                "unit_price": 89.50,
                "line_total": 179.00,
            }
        ],
        "subtotal": 179.00,
        "tax_amount": 17.90,
        "total_amount": 196.90,
        "currency": "USD",
    }


def test_money_and_date_normalization():
    assert normalize_money("$1,249.50") == 1249.50
    assert normalize_date("12th of October, 2026") == "2026-10-12"


def test_reflection_loop_recovers_on_second_attempt():
    invalid_payload = valid_payload()
    invalid_payload["currency"] = "INVALID"

    responses = [invalid_payload, valid_payload()]

    def fake_provider(prompt: str):
        return responses.pop(0)

    extractor = SchemaExtractor(provider=fake_provider)
    result = extractor.extract_with_retry("Example invoice text")

    assert result.execution_status == "REPAIRED_VIA_REFLECTION"
    assert result.attempts_used == 2
    assert result.validated_data is not None
    assert result.validated_data.currency == "USD"
    assert len(result.error_log) == 1


def test_irrecoverable_input_routes_to_dlq(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def fake_provider(prompt: str):
        return "this is not valid JSON or an invoice"

    extractor = SchemaExtractor(provider=fake_provider)
    result = extractor.extract_with_retry("completely unreadable document", max_retries=3)

    assert result.execution_status == "DLQ_FAILED"
    assert result.validated_data is None
    assert result.attempts_used == 3
    assert (tmp_path / "dlq" / "failed_extractions.jsonl").exists()