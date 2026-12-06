from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.user import PyObjectId


NotificationType = Literal[
    "appointment",
    "prescription",
    "lab_result",
    "radiology_result",
    "invoice",
    "payment",
    "system"
]


class NotificationCreate(BaseModel):
    hospital_id: PyObjectId
    recipient_id: PyObjectId
    type: NotificationType
    title: str = Field(min_length=2, max_length=120)
    message: str = Field(min_length=1, max_length=1000)
    data: dict = Field(default_factory=dict)
    dedupe_key: str | None = Field(default=None, max_length=200)

    @field_validator("title", "message")
    @classmethod
    def clean_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("dedupe_key")
    @classmethod
    def clean_dedupe_key(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None

        return value


class NotificationInDB(BaseModel):
    hospital_id: PyObjectId
    recipient_id: PyObjectId
    type: NotificationType
    title: str
    message: str
    data: dict = Field(default_factory=dict)
    dedupe_key: str | None = None
    is_read: bool = False
    read_at: datetime | None = None
    created_at: datetime
