from pydantic import BaseModel,EmailStr,Field,ConfigDict, BeforeValidator,field_validator
from typing import Literal, Annotated
from datetime import datetime
from bson import ObjectId
import phonenumbers

def convert_objectid(value):
    if isinstance(value, ObjectId):
        return str(value)
    return value

def validate_phone_number(value: str) -> str:
    try:
        phone = phonenumbers.parse(value, None)

        if not phonenumbers.is_valid_number(phone):
            raise ValueError("Invalid phone number")

        return phonenumbers.format_number(
            phone,
            phonenumbers.PhoneNumberFormat.E164
        )

    except phonenumbers.NumberParseException:
        raise ValueError("Invalid phone number format")
    
PyObjectId = Annotated[str, BeforeValidator(convert_objectid)]


UserRole = Literal[
    "super_admin",
    "hospital_admin",
    "doctor",
    "nurse",
    "receptionist",
    "lab_technician",
    "pharmacist",
    "accountant",
    "patient",
    "radiology_technician",
    "radiologist"
]


class UserCreate(BaseModel):
    full_name:str = Field(min_length=2, max_length=50)
    email:EmailStr
    phone_number: str
    @field_validator("phone_number")
    @classmethod
    def check_phone_number(cls, value):
        return validate_phone_number(value)
    password:str = Field(min_length=8)
    
class UserLogin(BaseModel):
    email:EmailStr
    password:str=Field(min_length=8)
    
class UserStatusDetails(BaseModel):
    deactivated_at:datetime|None = None
    deactivated_by:str|None = None
    deactivation_reason:str|None = None
    suspended_at:datetime|None = None
    suspended_by:str|None = None
    suspension_reason:str|None = None
    reactivated_at:datetime|None = None
    reactivated_by:str|None = None
    
class UserInDB(BaseModel):
    id:PyObjectId | None = Field( default=None,alias="_id")
    full_name:str = Field(min_length=2, max_length=50)
    email:EmailStr
    phone_number: str | None = None
    phone_verified_at: datetime | None = None
    password_hash:str
    role: UserRole = "patient"
    hospital_id: PyObjectId | None = None
    signature_path: str | None = None
    account_status:Literal["active","inactive","suspended"]
    created_at:datetime
    updated_at:datetime
    email_verified_at:datetime|None = None
    status_details:UserStatusDetails=Field(default_factory=UserStatusDetails)
    model_config=ConfigDict(from_attributes=True)
    
class UserResponse(BaseModel):
    id: PyObjectId = Field(alias="_id")
    full_name:str
    email:EmailStr
    role: UserRole = "patient"
    hospital_id: PyObjectId | None = None
    phone_number: str | None = None
    phone_verified_at: datetime | None = None
    account_status:Literal["active","inactive","suspended"]
    created_at:datetime
    updated_at:datetime
    permissions: list[str] = Field(default_factory=list)
    email_verified_at:datetime|None = None
    status_details:UserStatusDetails=Field(default_factory=UserStatusDetails)
    model_config=ConfigDict(from_attributes=True,populate_by_name=True)
    
class EmailVerificationRequest(BaseModel):
    token : str
    email: EmailStr

class EmailVerificationResendRequest(BaseModel):
    email: EmailStr
    
class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)
        
class RefreshTokenRequest(BaseModel):
    refresh_token: str

