from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from app.models.user import PyObjectId


class BedCreate(BaseModel):
    ward_id: PyObjectId
    bed_number: str = Field(min_length=1, max_length=30)
    bed_type: str = Field(min_length=2, max_length=50)

    @field_validator("bed_number", "bed_type")
    @classmethod
    def validate_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value


class BedStatusUpdate(BaseModel):
    status: Literal["available", "occupied"]


class BedInDB(BaseModel):
    hospital_id: PyObjectId
    ward_id: PyObjectId
    bed_number: str
    bed_type: str
    status: Literal["available", "occupied"] = "available"
    created_at: datetime
    updated_at: datetime