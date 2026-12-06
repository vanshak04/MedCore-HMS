from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.user import PyObjectId


class MedicineCreate(BaseModel):
    medicine_name: str = Field(min_length=2, max_length=150)
    generic_name: str = Field(min_length=2, max_length=150)

    form: Literal[
        "tablet",
        "capsule",
        "syrup",
        "injection",
        "topical"
    ]

    reorder_level: int = Field(ge=0)

    @field_validator("medicine_name", "generic_name")
    @classmethod
    def validate_names(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Name must contain at least 2 characters")

        return value


class MedicineInDB(BaseModel):
    hospital_id: PyObjectId
    medicine_name: str
    generic_name: str
    form: str
    reorder_level: int
    created_at: datetime
    updated_at: datetime


class MedicineBatchCreate(BaseModel):
    medicine_id: PyObjectId

    batch_number: str = Field(min_length=1, max_length=100)

    manufacturing_date: date
    expiry_date: date

    quantity: int = Field(gt=0)

    unit_cost: float = Field(ge=0, allow_inf_nan=False)
    mrp: float = Field(gt=0, allow_inf_nan=False)

    @field_validator("batch_number")
    @classmethod
    def validate_batch_number(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Batch number cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.manufacturing_date > date.today():
            raise ValueError("Manufacturing date cannot be in the future")

        if self.expiry_date <= self.manufacturing_date:
            raise ValueError("Expiry date must be after manufacturing date")

        if self.expiry_date <= date.today():
            raise ValueError("Cannot add expired medicine")

        return self


class MedicineBatchInDB(BaseModel):
    hospital_id: PyObjectId
    medicine_id: PyObjectId
    batch_number: str
    manufacturing_date: date
    expiry_date: date
    quantity: int
    unit_cost: float
    mrp: float
    status: Literal["active", "quarantined"] = "active"
    created_at: datetime
    updated_at: datetime
