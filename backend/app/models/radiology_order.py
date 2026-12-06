from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from app.models.user import PyObjectId


class RadiologyOrderCreate(BaseModel):
    patient_id: PyObjectId
    encounter_id: PyObjectId
    imaging_type: Literal["X-ray", "CT", "MRI", "Ultrasound", "Mammography", "Other"]
    body_part: str = Field(min_length=2, max_length=150)
    clinical_indication: str = Field(min_length=3, max_length=1000)
    priority: Literal["routine", "urgent", "stat"] = "routine"
    contrast_required: bool = False
    special_instructions: str | None = Field(default=None, max_length=1000)


class RadiologyReportCreate(BaseModel):
    findings: str = Field(min_length=3, max_length=10000)
    impression: str = Field(min_length=3, max_length=5000)
    recommendations: str | None = Field(default=None, max_length=2000)


class RadiologyOrderInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    encounter_id: PyObjectId
    doctor_id: PyObjectId
    imaging_type: str
    body_part: str
    clinical_indication: str
    priority: str
    contrast_required: bool
    special_instructions: str | None = None
    status: Literal[
        "pending",
        "scheduled",
        "in_progress",
        "completed",
        "reported",
        "approved",
        "cancelled"
    ] = "pending"
    report: dict | None = None
    created_at: datetime
    updated_at: datetime
