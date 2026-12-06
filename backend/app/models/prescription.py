
from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator
)

from app.models.user import PyObjectId


class PrescriptionMedicine(BaseModel):
    medicine_id: PyObjectId
    medicine_name: str = Field(min_length=2, max_length=150)
    form: Literal[
        "tablet",
        "capsule",
        "syrup",
        "injection",
        "topical"
    ]
    strength: str = Field(min_length=1, max_length=50)
    dosage: str = Field(min_length=1, max_length=100)
    frequency: Literal[
        "OD",
        "BD",
        "TDS",
        "QID",
        "SOS"
    ]
    duration_days: int = Field(ge=1, le=365)
    quantity: int = Field(ge=1, le=1000)
    instructions: str | None = Field(default=None, max_length=500)

    @field_validator("medicine_name", "strength", "dosage")
    @classmethod
    def validate_non_empty_strings(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("instructions")
    @classmethod
    def validate_instructions(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                return None
        return value


class PrescriptionCreate(BaseModel):
    patient_id: PyObjectId
    encounter_id: PyObjectId
    medicines: list[PrescriptionMedicine] = Field(
        min_length=1,
        max_length=30
    )
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_unique_medicines(self):
        medicine_ids = [
            str(medicine.medicine_id)
            for medicine in self.medicines
        ]

        if len(medicine_ids) != len(set(medicine_ids)):
            raise ValueError("Duplicate medicines are not allowed")

        return self

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                return None
        return value


class PrescriptionUpdate(BaseModel):
    medicines: list[PrescriptionMedicine] | None = Field(
        default=None,
        min_length=1,
        max_length=30
    )
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("medicines", "notes")
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                return None
        return value

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        if self.medicines is not None:
            medicine_ids = [
                str(medicine.medicine_id)
                for medicine in self.medicines
            ]

            if len(medicine_ids) != len(set(medicine_ids)):
                raise ValueError("Duplicate medicines are not allowed")

        return self


class PrescriptionInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    encounter_id: PyObjectId
    doctor_id: PyObjectId
    medicines: list[PrescriptionMedicine] = Field(
        min_length=1,
        max_length=30
    )
    notes: str | None = None
    status: Literal[
        "pending",
        "verified",
        "partially_dispensed",
        "dispensed",
        "cancelled"
    ] = "pending"
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def validate_unique_medicines(self):
        medicine_ids = [
            str(medicine.medicine_id)
            for medicine in self.medicines
        ]

        if len(medicine_ids) != len(set(medicine_ids)):
            raise ValueError("Duplicate medicines are not allowed")

        return self
