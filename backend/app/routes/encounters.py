from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import (
    encounters_collection,
    patients_collection,
    appointments_collection,
    encounter_versions_collection,
    client
)

from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.encounter import EncounterCreate,EncounterUpdate

from app.core.audit import create_audit_log


router = APIRouter(prefix="/encounters", tags=["Encounters"])


def validate_object_id(value: str | ObjectId) -> ObjectId:
    if isinstance(value, ObjectId):
        return value

    if not ObjectId.is_valid(str(value)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ID"
        )

    return ObjectId(str(value))


def serialize_encounter(encounter: dict):
    return {
        "id": str(encounter["_id"]),
        "hospital_id": str(encounter["hospital_id"]),
        "patient_id": str(encounter["patient_id"]),
        "doctor_id": str(encounter["doctor_id"]),
        "appointment_id": (
            str(encounter["appointment_id"])
            if encounter.get("appointment_id") else None
        ),
        "encounter_type": encounter["encounter_type"],
        "chief_complaint": encounter["chief_complaint"],
        "symptoms": encounter.get("symptoms", []),
        "clinical_notes": encounter.get("clinical_notes"),
        "diagnosis": encounter.get("diagnosis", []),
        "status": encounter["status"],
        "version": encounter.get("version", 0),
        "diagnosis_details": encounter.get("diagnosis_details", []),
        "treatment_plan": encounter.get("treatment_plan"),
        "allergies": encounter.get("allergies", []),
        "vaccination_history": encounter.get("vaccination_history", []),
        "family_history": encounter.get("family_history", []),
        "completed_at": encounter.get("completed_at"),
        "created_at": encounter["created_at"],
        "updated_at": encounter["updated_at"]
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_encounter(
    encounter_data: EncounterCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors can create encounters"
        )

    if not has_permission(current_user["role"], "encounters:create"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor is not assigned to a hospital"
        )

    patient_id = validate_object_id(encounter_data.patient_id)

    appointment_id = (
        validate_object_id(encounter_data.appointment_id)
        if encounter_data.appointment_id
        else None
    )

    patient = await patients_collection.find_one({
        "_id": patient_id,
        "hospital_id": hospital_id,
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )

    appointment = None

    if appointment_id:
        appointment = await appointments_collection.find_one({
            "_id": appointment_id,
            "patient_id": patient_id,
            "doctor_id": current_user["_id"],
            "hospital_id": hospital_id,
            "status": "CONFIRMED"
        })

        if not appointment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Valid appointment not found"
            )
        
    if appointment_id:
        existing_encounter = await encounters_collection.find_one({
            "appointment_id": appointment_id,
            "hospital_id": hospital_id
        })

        if existing_encounter:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An encounter already exists for this appointment"
            )

    now = datetime.now(timezone.utc)

    encounter_document = {
        "hospital_id": hospital_id,
        "patient_id": patient_id,
        "doctor_id": current_user["_id"],
        "appointment_id": appointment_id,
        "encounter_type": encounter_data.encounter_type,
        "chief_complaint": encounter_data.chief_complaint,
        "symptoms": encounter_data.symptoms,
        "clinical_notes": None,
        "diagnosis": [],
        "diagnosis_details": [],
        "treatment_plan": None,
        "allergies": [],
        "vaccination_history": [],
        "family_history": [],
        "status": "open",
        "version": 0,
        "created_at": now,
        "updated_at": now
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await encounters_collection.insert_one(
                encounter_document,
                session=session
            )

            await create_audit_log(
                user_id=current_user["_id"],
                action="encounter_created",
                resource_type="encounter",
                resource_id=result.inserted_id,
                details={
                    "patient_id": str(patient_id),
                    "encounter_type": encounter_data.encounter_type
                },
                session=session
            )

    encounter_document["_id"] = result.inserted_id

    return serialize_encounter(encounter_document)


@router.get("/")
async def get_encounters(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a hospital"
        )

    if role == "doctor":
        if not has_permission(role, "encounters:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role == "hospital_admin":
        if not has_permission(role, "hospital:manage"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {"hospital_id": hospital_id}

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    skip = (page - 1) * limit

    cursor = encounters_collection.find(query).sort(
        "created_at", -1
    ).skip(skip).limit(limit)

    encounters = await cursor.to_list(length=limit)
    total = await encounters_collection.count_documents(query)

    return {
        "items": [serialize_encounter(item) for item in encounters],
        "total": total,
        "page": page,
        "limit": limit
    }


@router.get("/{encounter_id}")
async def get_encounter(
    encounter_id: str,
    current_user: dict = Depends(get_current_user)
):
    encounter_id = validate_object_id(encounter_id)
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if role == "doctor":
        if not has_permission(role, "encounters:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": encounter_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role == "hospital_admin":
        if not has_permission(role, "hospital:manage"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": encounter_id,
            "hospital_id": hospital_id
        }

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    encounter = await encounters_collection.find_one(query)

    if not encounter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encounter not found"
        )

    return serialize_encounter(encounter)


@router.put("/{encounter_id}")
async def update_encounter(
    encounter_id: str,
    update_data: EncounterUpdate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can update encounters")

    if not has_permission(current_user["role"], "encounters:update"):
        raise HTTPException(status_code=403, detail="Permission denied")

    encounter_id = validate_object_id(encounter_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    update_fields = update_data.model_dump(exclude_unset=True)

    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields provided")

    query = {
        "_id": encounter_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"]
    }

    clinical_fields = [
        "chief_complaint",
        "symptoms",
        "clinical_notes",
        "diagnosis",
        "diagnosis_details",
        "treatment_plan",
        "allergies",
        "vaccination_history",
        "family_history"
    ]

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            encounter = await encounters_collection.find_one(query, session=session)

            if not encounter:
                raise HTTPException(status_code=404, detail="Encounter not found")

            if encounter.get("status") != "open":
                raise HTTPException(
                    status_code=409,
                    detail="Only open encounters can be updated"
                )

            current_version = encounter.get("version", 0)
            next_version = current_version + 1

            version_filter = {"version": current_version}
            if "version" not in encounter:
                version_filter = {"version": {"$exists": False}}

            snapshot = {
                key: encounter.get(key)
                for key in clinical_fields
            }

            await encounter_versions_collection.insert_one(
                {
                    "hospital_id": hospital_id,
                    "encounter_id": encounter_id,
                    "version": next_version,
                    "snapshot": snapshot,
                    "updated_by": current_user["_id"],
                    "created_at": now
                },
                session=session
            )

            update_fields["updated_at"] = now
            update_fields["version"] = next_version

            result = await encounters_collection.update_one(
                {
                    **query,
                    "status": "open",
                    **version_filter
                },
                {"$set": update_fields},
                session=session
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Encounter was changed or is no longer open. Please reload and try again."
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="encounter_updated",
                resource_type="encounter",
                resource_id=encounter_id,
                details={
                    "updated_fields": list(update_data.model_dump(exclude_unset=True).keys()),
                    "version": next_version
                },
                session=session
            )

    updated_encounter = await encounters_collection.find_one(query)

    if not updated_encounter:
        raise HTTPException(status_code=404, detail="Updated encounter not found")

    return serialize_encounter(updated_encounter)


@router.patch("/{encounter_id}/complete")
async def complete_encounter(
    encounter_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can complete encounters")

    if not has_permission(current_user["role"], "encounters:update"):
        raise HTTPException(status_code=403, detail="Permission denied")

    encounter_id = validate_object_id(encounter_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    query = {
        "_id": encounter_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"],
        "status": "open"
    }

    encounter = await encounters_collection.find_one(query)

    if not encounter:
        raise HTTPException(status_code=404, detail="Open encounter not found")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await encounters_collection.update_one(
                query,
                {
                    "$set": {
                        "status": "completed",
                        "completed_at": now,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Encounter could not be completed"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="encounter_completed",
                resource_type="encounter",
                resource_id=encounter_id,
                session=session
            )

    completed_encounter = await encounters_collection.find_one({
        "_id": encounter_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"]
    })

    return serialize_encounter(completed_encounter)
