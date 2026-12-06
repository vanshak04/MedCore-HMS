from fastapi import APIRouter, Depends, HTTPException, status, Request
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from datetime import datetime, timezone

from app.models.doctor_availability import (
    DoctorAvailabilityUpdate,
    DoctorAvailabilityInDB
)

from app.core.database import (
    doctor_availability_collection,
    doctor_profiles_collection,
    hospitals_collection,
    users_collection
)

from app.core.dependencies import get_current_user
from app.core.audit import create_audit_log

router = APIRouter(
    prefix="/doctor-availability",
    tags=["Doctor Availability"]
)


async def validate_schedule_access(
    hospital_object_id: ObjectId,
    doctor_object_id: ObjectId,
    current_user: dict
):
    role = current_user.get("role")

    if role == "doctor":
        if current_user["_id"] != doctor_object_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctors can only manage their own availability"
            )

    elif role == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(str(user_hospital_id)) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage availability in another hospital"
            )

    elif role != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to manage doctor availability"
        )

    hospital = await hospitals_collection.find_one({
        "_id": hospital_object_id,
        "status": "active"
    })

    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found or inactive"
        )

    doctor_profile = await doctor_profiles_collection.find_one({
        "user_id": doctor_object_id,
        "hospital_id": hospital_object_id
    })

    if doctor_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found in this hospital"
        )
        
    doctor = await users_collection.find_one({
        "_id": doctor_object_id,
        "hospital_id": hospital_object_id,
        "role": "doctor",
        "account_status": "active"
    })

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active doctor account not found"
        )


@router.post(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorAvailabilityInDB,
    status_code=status.HTTP_201_CREATED
)
async def create_doctor_availability(
    hospital_id: str,
    doctor_id: str,
    availability_data: DoctorAvailabilityUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or doctor ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    doctor_object_id = ObjectId(doctor_id)

    await validate_schedule_access(
        hospital_object_id,
        doctor_object_id,
        current_user
    )

    now = datetime.now(timezone.utc)

    availability_document = {
        "hospital_id": hospital_object_id,
        "doctor_id": doctor_object_id,
        "weekly_schedule": [
            day.model_dump(mode="json")
            for day in availability_data.weekly_schedule
        ],
        "timezone": availability_data.timezone,
        "slot_duration_minutes": availability_data.slot_duration_minutes,
        "created_at": now,
        "updated_at": now
    }

    try:
        result = await doctor_availability_collection.insert_one(
            availability_document
        )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A weekly availability schedule already exists for this doctor"
        )

    availability_document["_id"] = result.inserted_id

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="CREATE",
        resource="doctor_availability",
        resource_id=str(result.inserted_id),
        request=request,
        details={
            "hospital_id": str(hospital_object_id),
            "doctor_id": str(doctor_object_id)
        }
    )

    return availability_document


@router.get(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorAvailabilityInDB
)
async def get_doctor_availability(
    hospital_id: str,
    doctor_id: str,
    current_user: dict = Depends(get_current_user)
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or doctor ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    doctor_object_id = ObjectId(doctor_id)

    await validate_schedule_access(
        hospital_object_id,
        doctor_object_id,
        current_user
    )

    availability = await doctor_availability_collection.find_one({
        "hospital_id": hospital_object_id,
        "doctor_id": doctor_object_id
    })

    if availability is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor availability schedule not found"
        )

    return availability


@router.put(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorAvailabilityInDB
)
async def update_doctor_availability(
    hospital_id: str,
    doctor_id: str,
    availability_data: DoctorAvailabilityUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or doctor ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    doctor_object_id = ObjectId(doctor_id)

    await validate_schedule_access(
        hospital_object_id,
        doctor_object_id,
        current_user
    )

    update_data = {
        "weekly_schedule": [
            day.model_dump(mode="json")
            for day in availability_data.weekly_schedule
        ],
        "timezone": availability_data.timezone,
        "slot_duration_minutes": availability_data.slot_duration_minutes,
        "updated_at": datetime.now(timezone.utc)
    }

    result = await doctor_availability_collection.update_one(
        {
            "hospital_id": hospital_object_id,
            "doctor_id": doctor_object_id
        },
        {"$set": update_data}
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor availability schedule not found"
        )

    updated_availability = await doctor_availability_collection.find_one({
        "hospital_id": hospital_object_id,
        "doctor_id": doctor_object_id
    })

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="UPDATE",
        resource="doctor_availability",
        resource_id=str(updated_availability["_id"]),
        request=request,
        details={
            "hospital_id": str(hospital_object_id),
            "doctor_id": str(doctor_object_id)
        }
    )

    return updated_availability