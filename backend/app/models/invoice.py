from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    model_validator,
    field_validator
)

from app.models.user import PyObjectId


def validate_money(value):
    try:
        amount = Decimal(str(value))

        if not amount.is_finite():
            raise ValueError("Amount must be finite")

        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError("Amount cannot have more than 2 decimal places")

        return value

    except (InvalidOperation, TypeError):
        raise ValueError("Invalid monetary amount")


class InvoiceLineItem(BaseModel):
    category: Literal[
        "consultation",
        "lab",
        "medicine",
        "room"
    ]

    description: str = Field(min_length=2, max_length=200)
    quantity: int = Field(gt=0, le=10000)
    unit_price: float = Field(
        ge=0,
        allow_inf_nan=False
    )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Description must contain at least 2 characters")

        return value

    @field_validator("unit_price")
    @classmethod
    def validate_unit_price(cls, value):
        return validate_money(value)

    @property
    def line_total(self):
        total = (
            Decimal(str(self.unit_price)) * self.quantity
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        return float(total)


class InvoiceCreate(BaseModel):
    patient_id: PyObjectId
    encounter_id: PyObjectId | None = None

    line_items: list[InvoiceLineItem] = Field(
        min_length=1,
        max_length=100
    )

    discount_amount: float = Field(
        default=0,
        ge=0,
        allow_inf_nan=False
    )

    tax_amount: float = Field(
        default=0,
        ge=0,
        allow_inf_nan=False
    )

    notes: str | None = Field(
        default=None,
        max_length=1000
    )

    @field_validator("discount_amount", "tax_amount")
    @classmethod
    def validate_amounts(cls, value):
        return validate_money(value)

    @model_validator(mode="after")
    def validate_invoice_amounts(self):
        subtotal = sum(
            (
                Decimal(str(item.unit_price)) * item.quantity
                for item in self.line_items
            ),
            Decimal("0")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        if Decimal(str(self.discount_amount)) > subtotal:
            raise ValueError("Discount cannot exceed subtotal")

        return self


class InvoiceUpdate(BaseModel):
    line_items: list[InvoiceLineItem] | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    discount_amount: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )

    tax_amount: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )

    notes: str | None = Field(
        default=None,
        max_length=1000
    )

    @field_validator("discount_amount", "tax_amount")
    @classmethod
    def validate_amounts(cls, value):
        if value is not None:
            return validate_money(value)

        return value

    @model_validator(mode="after")
    def validate_not_empty(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        return self


class InvoiceInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    encounter_id: PyObjectId | None = None
    invoice_number: str

    line_items: list[InvoiceLineItem]

    subtotal: float = Field(ge=0, allow_inf_nan=False)
    discount_amount: float = Field(ge=0, allow_inf_nan=False)
    tax_amount: float = Field(ge=0, allow_inf_nan=False)
    total_amount: float = Field(ge=0, allow_inf_nan=False)

    amount_paid: float = Field(default=0, ge=0, allow_inf_nan=False)
    balance_due: float = Field(ge=0, allow_inf_nan=False)

    currency: str = "INR"

    status: Literal[
        "draft",
        "issued",
        "partially_paid",
        "paid",
        "cancelled"
    ] = "draft"

    notes: str | None = None

    created_by: PyObjectId
    finalised_by: PyObjectId | None = None

    created_at: datetime
    updated_at: datetime
    finalised_at: datetime | None = None

    @field_validator(
        "subtotal",
        "discount_amount",
        "tax_amount",
        "total_amount",
        "amount_paid",
        "balance_due"
    )
    @classmethod
    def validate_money_fields(cls, value):
        return validate_money(value)


class PaymentCreate(BaseModel):
    amount: float = Field(
        gt=0,
        allow_inf_nan=False
    )

    payment_method: Literal[
        "cash",
        "razorpay"
    ]

    transaction_reference: str | None = Field(
        default=None,
        max_length=200
    )

    @field_validator("amount")
    @classmethod
    def validate_payment_amount(cls, value):
        return validate_money(value)
    
    @field_validator("transaction_reference")
    @classmethod
    def validate_transaction_reference(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                return None
        return value


class PaymentInDB(BaseModel):
    hospital_id: PyObjectId
    invoice_id: PyObjectId
    patient_id: PyObjectId

    amount: float = Field(
        gt=0,
        allow_inf_nan=False
    )

    currency: str = "INR"

    payment_method: Literal[
        "cash",
        "razorpay"
    ]

    status: Literal[
        "pending",
        "completed",
        "failed",
        "refunded"
    ] = "pending"

    transaction_reference: str | None = None

    received_by: PyObjectId | None = None
    created_at: datetime
    updated_at: datetime

    @field_validator("amount")
    @classmethod
    def validate_payment_amount(cls, value):
        return validate_money(value)
