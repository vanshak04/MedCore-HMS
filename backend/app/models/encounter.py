
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from app.models.user import PyObjectId



class DiagnosisDetail(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    icd10_code: str | None = Field(default=None, max_length=20)
    diagnosis_type: Literal["suspected", "confirmed"] = "confirmed"


class AllergyEntry(BaseModel):
    allergen: str = Field(min_length=2, max_length=200)
    reaction: str = Field(min_length=2, max_length=500)
    severity: Literal["mild", "moderate", "severe", "unknown"] = "unknown"


class VaccinationEntry(BaseModel):
    vaccine_name: str = Field(min_length=2, max_length=200)
    administered_on: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class FamilyHistoryEntry(BaseModel):
    condition: str = Field(min_length=2, max_length=200)
    relationship: str = Field(min_length=2, max_length=100)
    notes: str | None = Field(default=None, max_length=500)



class EncounterCreate(BaseModel):
    patient_id: PyObjectId
    appointment_id: PyObjectId | None = None
    encounter_type: Literal["OPD", "IPD", "emergency"]
    chief_complaint: str = Field(min_length=3, max_length=500)
    symptoms: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("symptoms")
    @classmethod
    def validate_symptoms(cls, value):
        cleaned = [symptom.strip() for symptom in value]

        if any(not symptom for symptom in cleaned):
            raise ValueError("Symptoms cannot contain empty values")

        return cleaned



class EncounterUpdate(BaseModel):
    chief_complaint: str | None = Field(default=None, min_length=3, max_length=500)
    symptoms: list[str] | None = Field(default=None, max_length=30)
    clinical_notes: str | None = Field(default=None, max_length=10000)

   
    diagnosis: list[str] | None = Field(default=None, max_length=30)

    
    diagnosis_details: list[DiagnosisDetail] | None = Field(
        default=None, max_length=30
    )

   
    treatment_plan: str | None = Field(default=None, max_length=10000)

    
    allergies: list[AllergyEntry] | None = Field(default=None, max_length=50)
    vaccination_history: list[VaccinationEntry] | None = Field(
        default=None, max_length=100
    )
    family_history: list[FamilyHistoryEntry] | None = Field(
        default=None, max_length=50
    )

    @field_validator(
        "chief_complaint",
        "symptoms",
        "clinical_notes",
        "diagnosis",
        "diagnosis_details",
        "treatment_plan",
        "allergies",
        "vaccination_history",
        "family_history"
    )
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value




class EncounterInDB(BaseModel):
    hospital_id: PyObjectId
    patient_id: PyObjectId
    doctor_id: PyObjectId
    appointment_id: PyObjectId | None = None

    encounter_type: Literal["OPD", "IPD", "emergency"]
    chief_complaint: str
    symptoms: list[str] = Field(default_factory=list)
    clinical_notes: str | None = None

    diagnosis: list[str] = Field(default_factory=list)
    diagnosis_details: list[DiagnosisDetail] = Field(default_factory=list)

    treatment_plan: str | None = None
    allergies: list[AllergyEntry] = Field(default_factory=list)
    vaccination_history: list[VaccinationEntry] = Field(default_factory=list)
    family_history: list[FamilyHistoryEntry] = Field(default_factory=list)

    status: Literal["open", "completed", "cancelled"] = "open"
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class EncounterResponse(BaseModel):
    id: str
    hospital_id: str
    patient_id: str
    doctor_id: str
    appointment_id: str | None = None

    encounter_type: Literal["OPD", "IPD", "emergency"]
    chief_complaint: str
    symptoms: list[str]
    clinical_notes: str | None

    diagnosis: list[str]
    diagnosis_details: list[DiagnosisDetail] = Field(default_factory=list)

    treatment_plan: str | None = None
    allergies: list[AllergyEntry] = Field(default_factory=list)
    vaccination_history: list[VaccinationEntry] = Field(default_factory=list)
    family_history: list[FamilyHistoryEntry] = Field(default_factory=list)

    status: Literal["open", "completed", "cancelled"]
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
