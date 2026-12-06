from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class LineItem(BaseModel):
    description: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    unit_price: float = Field(gt=0)
    line_total: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_line_total(self) -> "LineItem":
        expected = self.quantity * self.unit_price
        if abs(expected - self.line_total) > 0.02:
            raise ValueError(
                f"line_total must equal quantity × unit_price "
                f"({expected:.2f}), got {self.line_total:.2f}"
            )
        return self


class InvoiceExtraction(BaseModel):
    invoice_number: str = Field(min_length=1)
    vendor_name: str = Field(min_length=1)
    invoice_date: date
    line_items: list[LineItem] = Field(min_length=1)
    subtotal: float = Field(ge=0)
    tax_amount: float = Field(ge=0)
    total_amount: float = Field(gt=0)
    currency: Literal["USD", "EUR", "GBP"]

    @field_validator("invoice_number", "vendor_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def validate_invoice_total(self) -> "InvoiceExtraction":
        calculated_total = sum(item.line_total for item in self.line_items) + self.tax_amount

        if abs(calculated_total - self.total_amount) > 0.02:
            raise ValueError(
                f"Invoice total mismatch: line items + tax = "
                f"{calculated_total:.2f}, but total_amount is "
                f"{self.total_amount:.2f}"
            )
        return self