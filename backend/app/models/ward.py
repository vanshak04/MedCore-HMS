from datetime import datetime

from pydantic import BaseModel, Field
from app.models.user import PyObjectId


class WardCreate(BaseModel):
    ward_name: str = Field(min_length=2, max_length=100)
    ward_type: str = Field(min_length=2, max_length=50)
    floor: str = Field(min_length=1, max_length=30)
    description: str | None = Field(default=None, max_length=500)


class WardInDB(BaseModel):
    hospital_id: PyObjectId
    ward_name: str
    ward_type: str
    floor: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime
