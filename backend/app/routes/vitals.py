from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.database import (
    vitals_collection,
    patients_collection,
    encounters_collection,
    client,
)
from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.vitals import VitalsCreate
from app.core.audit import create_audit_log

router = APIRouter(prefix="/vitals", tags=["Vitals"])


def validate_object_id(value: str | ObjectId) -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    if not ObjectId.is_valid(str(value)):
        raise HTTPException(status_code=400, detail="Invalid ID")
    return ObjectId(str(value))


def serialize_vitals(vitals: dict):
    return {
        "id": str(vitals["_id"]),
        "hospital_id": str(vitals["hospital_id"]),
        "patient_id": str(vitals["patient_id"]),
        "encounter_id": str(vitals["encounter_id"]),
        "recorded_by": str(vitals["recorded_by"]),
        "systolic_bp": vitals["systolic_bp"],
        "diastolic_bp": vitals["diastolic_bp"],
        "heart_rate": vitals["heart_rate"],
        "temperature": vitals["temperature"],
        "respiratory_rate": vitals["respiratory_rate"],
        "oxygen_saturation": vitals["oxygen_saturation"],
        "height_cm": vitals.get("height_cm"),
        "weight_kg": vitals.get("weight_kg"),
        "bmi": vitals.get("bmi"),
        "blood_glucose": vitals.get("blood_glucose"),
        "notes": vitals.get("notes"),
        "recorded_at": vitals["recorded_at"],
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_vitals(
    vitals_data: VitalsCreate,
    current_user: dict = Depends(get_current_user),
):
    role = current_user["role"]

    if role not in {"doctor", "nurse"} or not has_permission(role, "vitals:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")
    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    patient_id = validate_object_id(vitals_data.patient_id)
    encounter_id = validate_object_id(vitals_data.encounter_id)

    patient_query = {
        "_id": patient_id,
        "hospital_id": hospital_id,
        "is_deleted": False,
    }

    if role == "nurse":
        patient_query["assigned_staff_ids"] = current_user["_id"]

    patient = await patients_collection.find_one(patient_query)
    if not patient:
        if role == "nurse":
            raise HTTPException(status_code=403, detail="Patient not found or not assigned to you")
        raise HTTPException(status_code=404, detail="Patient not found")

    encounter_query = {
        "_id": encounter_id,
        "patient_id": patient_id,
        "hospital_id": hospital_id,
        "status": "open",
    }

    if role == "doctor":
        encounter_query["doctor_id"] = current_user["_id"]

    encounter = await encounters_collection.find_one(encounter_query)
    if not encounter:
        raise HTTPException(
            status_code=404,
            detail="Open encounter not found or you are not authorized",
        )

    bmi = None
    if vitals_data.height_cm is not None and vitals_data.weight_kg is not None:
        height_m = vitals_data.height_cm / 100
        bmi = round(vitals_data.weight_kg / (height_m ** 2), 2)

    now = datetime.now(timezone.utc)
    vitals_document = {
        "hospital_id": hospital_id,
        "patient_id": patient_id,
        "encounter_id": encounter_id,
        "recorded_by": current_user["_id"],
        "systolic_bp": vitals_data.systolic_bp,
        "diastolic_bp": vitals_data.diastolic_bp,
        "heart_rate": vitals_data.heart_rate,
        "temperature": vitals_data.temperature,
        "respiratory_rate": vitals_data.respiratory_rate,
        "oxygen_saturation": vitals_data.oxygen_saturation,
        "height_cm": vitals_data.height_cm,
        "weight_kg": vitals_data.weight_kg,
        "bmi": bmi,
        "blood_glucose": vitals_data.blood_glucose,
        "notes": vitals_data.notes,
        "recorded_at": now,
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await vitals_collection.insert_one(vitals_document, session=session)
            await create_audit_log(
                user_id=current_user["_id"],
                action="vitals_recorded",
                resource_type="vitals",
                resource_id=result.inserted_id,
                details={
                    "patient_id": str(patient_id),
                    "encounter_id": str(encounter_id),
                },
                session=session,
            )

    vitals_document["_id"] = result.inserted_id
    return serialize_vitals(vitals_document)


@router.get("/encounter/{encounter_id}")
async def get_encounter_vitals(
    encounter_id: str,
    current_user: dict = Depends(get_current_user),
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    encounter_query = {
        "_id": validate_object_id(encounter_id),
        "hospital_id": hospital_id,
    }

    if role == "doctor":
        if not has_permission(role, "encounters:read"):
            raise HTTPException(status_code=403, detail="Permission denied")
        encounter_query["doctor_id"] = current_user["_id"]
    elif role == "nurse":
        if not has_permission(role, "vitals:create"):
            raise HTTPException(status_code=403, detail="Permission denied")
    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    encounter = await encounters_collection.find_one(encounter_query)
    if not encounter:
        raise HTTPException(status_code=404, detail="Encounter not found")

    if role == "nurse":
        patient = await patients_collection.find_one({
            "_id": encounter["patient_id"],
            "hospital_id": hospital_id,
            "is_deleted": False,
            "assigned_staff_ids": current_user["_id"],
        })
        if not patient:
            raise HTTPException(status_code=403, detail="Patient not assigned to you")

    cursor = vitals_collection.find({
        "encounter_id": encounter["_id"],
        "hospital_id": hospital_id,
    }).sort("recorded_at", -1)

    vitals_records = await cursor.to_list(length=100)

    return {
        "encounter_id": str(encounter["_id"]),
        "total": len(vitals_records),
        "items": [serialize_vitals(item) for item in vitals_records],
    }
