
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.user import PyObjectId


class LabTestItem(BaseModel):
    test_name: str = Field(min_length=2, max_length=150)
    instructions: str | None = Field(default=None, max_length=500)

    @field_validator("test_name")
    @classmethod
    def validate_test_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Test name must contain at least 2 characters")
        return value

    @field_validator("instructions")
    @classmethod
    def validate_instructions(cls, value):
        if value is not None:
            value = value.strip()
            return value or None
        return value


class LabOrderCreate(BaseModel):
    patient_id: PyObjectId
    encounter_id: PyObjectId
    tests: list[LabTestItem] = Field(min_length=1, max_length=50)
    clinical_notes: str | None = Field(default=None, max_length=2000)
    priority: Literal["routine", "urgent", "stat"] = "routine"

    @model_validator(mode="after")
    def validate_unique_tests(self):
        test_names = [test.test_name.casefold() for test in self.tests]

        if len(test_names) != len(set(test_names)):
            raise ValueError("Duplicate tests are not allowed")

        return self

    @field_validator("clinical_notes")
    @classmethod
    def validate_clinical_notes(cls, value):
        if value is not None:
            value = value.strip()
            return value or None
        return value


class LabResultCreate(BaseModel):
    test_index: int = Field(ge=0)
    result: str = Field(min_length=1, max_length=5000)
    unit: str | None = Field(default=None, max_length=50)
    reference_range: str | None = Field(default=None, max_length=100)
    interpretation: Literal["normal", "abnormal", "critical"] | None = None

    @field_validator("result")
    @classmethod
    def validate_result(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Result cannot be empty")
        return value

    @field_validator("unit", "reference_range")
    @classmethod
    def validate_optional_fields(cls, value):
        if value is not None:
            value = value.strip()
            return value or None
        return value


class LabTestRecord(BaseModel):
    test_name: str
    instructions: str | None = None
    result: str | None = None
    unit: str | None = None
    reference_range: str | None = None
    interpretation: Literal["normal", "abnormal", "critical"] | None = None
    result_entered_at: datetime | None = None


class LabOrderInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    encounter_id: PyObjectId
    doctor_id: PyObjectId
    tests: list[LabTestRecord]
    clinical_notes: str | None = None
    priority: Literal["routine", "urgent", "stat"]
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "approved",
        "cancelled"
    ] = "pending"
    approved_by: PyObjectId | None = None
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
