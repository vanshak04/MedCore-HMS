from pydantic import BaseModel, Field, model_validator, field_validator, ConfigDict
from datetime import time, datetime
from app.models.user import PyObjectId
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class AvailabilityPeriod(BaseModel):
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time")
        return self


class AvailabilityDay(BaseModel):
    weekday: int = Field(ge=0, le=6)
    periods: list[AvailabilityPeriod] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_periods(self):
        sorted_periods = sorted(
            self.periods,
            key=lambda period: period.start_time
        )

        for index in range(1, len(sorted_periods)):
            if sorted_periods[index].start_time < sorted_periods[index - 1].end_time:
                raise ValueError("Availability periods cannot overlap")

        return self


class DoctorAvailabilityUpdate(BaseModel):
    weekly_schedule: list[AvailabilityDay] = Field(min_length=1)
    timezone: str
    slot_duration_minutes: int = Field(ge=5, le=240)

    @model_validator(mode="after")
    def validate_unique_weekdays(self):
        weekdays = [day.weekday for day in self.weekly_schedule]

        if len(weekdays) != len(set(weekdays)):
            raise ValueError("Each weekday can only appear once")

        return self

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise ValueError("Invalid timezone")

        return value


class DoctorAvailabilityInDB(BaseModel):
    id: PyObjectId | None = Field(default=None, alias="_id")
    doctor_id: PyObjectId
    hospital_id: PyObjectId
    weekly_schedule: list[AvailabilityDay]
    timezone: str
    slot_duration_minutes: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True
    )