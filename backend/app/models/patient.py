from pydantic import BaseModel, Field, EmailStr, ConfigDict, field_validator, model_validator
from typing import Literal
from datetime import datetime, date
from app.models.user import PyObjectId, validate_phone_number


class EmergencyContact(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    relationship: str = Field(min_length=2, max_length=50)
    phone_number: str

    @field_validator("phone_number")
    @classmethod
    def check_phone_number(cls, value):
        return validate_phone_number(value)


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    date_of_birth: date
    gender: Literal["male", "female", "other"]
    blood_group: Literal[
        "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"
    ] | None = None
    phone_number: str
    email: EmailStr | None = None
    address: str = Field(min_length=5, max_length=250)
    emergency_contact: EmergencyContact

    @field_validator("phone_number")
    @classmethod
    def check_phone_number(cls, value):
        return validate_phone_number(value)

    @field_validator("date_of_birth")
    @classmethod
    def check_date_of_birth(cls, value):
        if value >= date.today():
            raise ValueError("Date of birth must be in the past")
        return value

class PatientUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    date_of_birth: date | None = None
    gender: Literal["male", "female", "other"] | None = None
    blood_group: Literal[
        "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"
    ] | None = None
    phone_number: str | None = None
    email: EmailStr | None = None
    address: str | None = Field(default=None, min_length=5, max_length=250)
    emergency_contact: EmergencyContact | None = None
    
    
    @field_validator("phone_number")
    @classmethod
    def check_phone_number(cls, value):
        if value is not None:
            return validate_phone_number(value)
        return value

    @field_validator("date_of_birth")
    @classmethod
    def check_date_of_birth(cls, value):
        if value is not None and value >= date.today():
            raise ValueError("Date of birth must be in the past")
        return value
    
    @model_validator(mode="after")
    def prevent_null_required_fields(self):
        required_fields = {
            "full_name",
            "date_of_birth",
            "gender",
            "phone_number",
            "address",
            "emergency_contact"
        }

        for field in required_fields:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self

class PatientInDB(BaseModel):
    assigned_staff_ids: list[PyObjectId] = Field(default_factory=list)
    id: PyObjectId | None = Field(default=None, alias="_id")
    hospital_id: PyObjectId
    patient_number: str
    user_id: PyObjectId | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    full_name: str
    date_of_birth: date
    gender: Literal["male", "female", "other"]
    blood_group: Literal[
        "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"
    ] | None = None
    phone_number: str
    email: EmailStr | None = None
    address: str
    emergency_contact: EmergencyContact
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )


class PatientResponse(BaseModel):
    id: PyObjectId = Field(alias="_id")
    hospital_id: PyObjectId
    patient_number: str
    user_id: PyObjectId | None = None
    full_name: str
    date_of_birth: date
    gender: Literal["male", "female", "other"]
    blood_group: Literal[
        "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"
    ] | None = None
    phone_number: str
    email: EmailStr | None = None
    address: str
    emergency_contact: EmergencyContact
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )
    
class PatientStaffAssignment(BaseModel):
    staff_user_id: str
    
class PatientSelfRegistration(PatientCreate):
    hospital_id: PyObjectId
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)