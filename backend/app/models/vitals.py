from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.models.user import PyObjectId


class VitalsCreate(BaseModel):
    patient_id: PyObjectId
    encounter_id: PyObjectId
    systolic_bp: int = Field(ge=50, le=300)
    diastolic_bp: int = Field(ge=30, le=200)
    heart_rate: int = Field(ge=20, le=300)
    temperature: float = Field(ge=25, le=45, allow_inf_nan=False)
    respiratory_rate: int = Field(ge=1, le=100)
    oxygen_saturation: float = Field(ge=0, le=100, allow_inf_nan=False)
    height_cm: float | None = Field(default=None, gt=0, le=300, allow_inf_nan=False)
    weight_kg: float | None = Field(default=None, gt=0, le=700, allow_inf_nan=False)
    blood_glucose: float | None = Field(default=None, ge=0, le=2000, allow_inf_nan=False)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("diastolic_bp")
    @classmethod
    def validate_diastolic_bp(cls, value, info):
        systolic = info.data.get("systolic_bp")
        if systolic is not None and value >= systolic:
            raise ValueError("Diastolic BP must be lower than systolic BP")
        return value


class VitalsInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    encounter_id: PyObjectId
    recorded_by: PyObjectId
    systolic_bp: int
    diastolic_bp: int
    heart_rate: int
    temperature: float
    respiratory_rate: int
    oxygen_saturation: float
    height_cm: float | None = None
    weight_kg: float | None = None
    bmi: float | None = None
    blood_glucose: float | None = None
    notes: str | None = None
    recorded_at: datetime
