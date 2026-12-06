from pydantic import ValidationError
import pytest

from src.schemas import InvoiceExtraction, LineItem


def valid_invoice_data() -> dict:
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
        ],
        "subtotal": 428.99,
        "tax_amount": 42.90,
        "total_amount": 471.89,
        "currency": "USD",
    }


def test_valid_invoice_passes_schema_validation():
    invoice = InvoiceExtraction(**valid_invoice_data())

    assert invoice.invoice_number == "INV-2026-1042"
    assert invoice.total_amount == 471.89
    assert len(invoice.line_items) == 2


def test_invalid_quantity_is_rejected():
    data = valid_invoice_data()
    data["line_items"][0]["quantity"] = 0

    with pytest.raises(ValidationError):
        InvoiceExtraction(**data)


def test_invoice_total_mismatch_is_rejected():
    data = valid_invoice_data()
    data["total_amount"] = 999.99

    with pytest.raises(ValidationError, match="Invoice total mismatch"):
        InvoiceExtraction(**data)


def test_line_item_math_mismatch_is_rejected():
    with pytest.raises(ValidationError, match="line_total must equal"):
        LineItem(
            description="Bad total example",
            quantity=2,
            unit_price=20.00,
            line_total=35.00,
        )