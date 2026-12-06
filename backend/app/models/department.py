from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Literal
from datetime import datetime
from app.models.user import PyObjectId


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return " ".join(value.strip().split())


class DepartmentInDB(BaseModel):
    id: PyObjectId | None = Field(default=None, alias="_id")
    hospital_id: PyObjectId
    name: str
    description: str | None = None
    status: Literal["active", "inactive"] = "active"
    created_by: PyObjectId
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )


class DepartmentResponse(BaseModel):
    id: PyObjectId = Field(alias="_id")
    hospital_id: PyObjectId
    name: str
    description: str | None = None
    status: Literal["active", "inactive"]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is not None:
            return " ".join(value.strip().split())
        return value