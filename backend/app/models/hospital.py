from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from typing import Literal
from datetime import datetime
from app.models.user import PyObjectId,UserCreate
from typing import Literal

class HospitalCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    registration_number: str = Field(min_length=2, max_length=50)
    email: EmailStr
    phone_number: str
    address: str = Field(min_length=5, max_length=250)
    @field_validator("registration_number")
    @classmethod
    def normalize_registration_number(cls, value: str) -> str:
        return value.strip().upper()

class HospitalInDB(BaseModel):
    id: PyObjectId | None = Field(default=None, alias="_id")
    name: str
    registration_number: str
    email: EmailStr
    phone_number: str
    address: str
    status: Literal["pending", "active", "inactive", "suspended"] = "pending"
    created_by: PyObjectId
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )


class HospitalResponse(BaseModel):
    id: PyObjectId = Field(alias="_id")
    name: str
    registration_number: str
    email: EmailStr
    phone_number: str
    address: str
    status: Literal["pending", "active", "inactive", "suspended"]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )
    
class StaffAssignmentRequest(BaseModel):
    user_id: PyObjectId
    role: Literal[
        "hospital_admin",
        "doctor",
        "nurse",
        "receptionist",
        "lab_technician",
        "pharmacist",
        "accountant"
    ]
    
class HospitalRegistrationRequest(BaseModel):
    hospital: HospitalCreate
    admin: UserCreate