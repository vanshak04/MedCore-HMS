from pydantic import BaseModel, Field, field_validator
from typing import Literal
from datetime import datetime, timezone
from app.models.user import PyObjectId


AppointmentType = Literal["NORMAL", "EMERGENCY"]
AppointmentStatus = Literal[
    "PENDING",
    "CONFIRMED",
    "IN_PROGRESS",
    "COMPLETED",
    "CANCELLED",
    "NO_SHOW"
]


class AppointmentCreate(BaseModel):
    patient_id: PyObjectId
    doctor_id: PyObjectId
    department_id: PyObjectId
    scheduled_at: datetime
    duration_minutes: int = Field(default=30, ge=10, le=240)
    reason: str = Field(min_length=3, max_length=500)
    appointment_type: AppointmentType = "NORMAL"

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")

        if value <= datetime.now(timezone.utc):
            raise ValueError("Appointment must be scheduled in the future")

        return value


class AppointmentUpdate(BaseModel):
    scheduled_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=10, le=240)
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value):
        if value is None:
            raise ValueError("Scheduled time cannot be null")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")

        if value <= datetime.now(timezone.utc):
            raise ValueError("Appointment must be scheduled in the future")

        return value

    @field_validator("duration_minutes", "reason")
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class AppointmentInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    doctor_id: PyObjectId
    department_id: PyObjectId
    created_by: PyObjectId
    scheduled_at: datetime
    ends_at: datetime
    duration_minutes: int
    reason: str
    appointment_type: AppointmentType = "NORMAL"
    status: AppointmentStatus = "PENDING"
    created_at: datetime
    updated_at: datetime


class PatientAppointmentCreate(BaseModel):
    doctor_id: PyObjectId
    department_id: PyObjectId
    scheduled_at: datetime
    duration_minutes: int = Field(default=30, ge=10, le=240)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")

        if value <= datetime.now(timezone.utc):
            raise ValueError("Appointment must be scheduled in the future")

        return value


class PatientAppointmentReschedule(BaseModel):
    scheduled_at: datetime

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")

        if value <= datetime.now(timezone.utc):
            raise ValueError("Appointment must be scheduled in the future")

        return value
