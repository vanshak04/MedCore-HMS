from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import datetime
from app.models.user import PyObjectId


class DoctorProfileCreate(BaseModel):
    department_ids: list[PyObjectId] = Field(min_length=1)
    specialization: str = Field(min_length=2, max_length=100)
    qualification: list[str] = Field(min_length=1)
    license_number: str = Field(min_length=3, max_length=100)
    experience_years: int = Field(ge=0, le=80)

    @field_validator("license_number")
    @classmethod
    def normalize_license_number(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("department_ids")
    @classmethod
    def validate_unique_departments(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Duplicate department IDs are not allowed")
        return value


class DoctorProfileInDB(BaseModel):
    id: PyObjectId | None = Field(default=None, alias="_id")
    user_id: PyObjectId
    hospital_id: PyObjectId
    department_ids: list[PyObjectId]
    specialization: str
    qualification: list[str]
    license_number: str
    experience_years: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )


class DoctorProfileResponse(BaseModel):
    id: PyObjectId = Field(alias="_id")
    user_id: PyObjectId
    hospital_id: PyObjectId
    department_ids: list[PyObjectId]
    specialization: str
    qualification: list[str]
    license_number: str
    experience_years: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )
    
class DoctorProfileUpdate(BaseModel):
    specialization: str | None = Field(default=None, min_length=2, max_length=100)
    qualification: list[str] | None = Field(default=None, min_length=1)
    license_number: str | None = Field(default=None, min_length=3, max_length=100)
    experience_years: int | None = Field(default=None, ge=0, le=80)

    @field_validator("license_number")
    @classmethod
    def normalize_license_number(cls, value: str | None) -> str | None:
        if value is not None:
            return value.strip().upper()
        return value