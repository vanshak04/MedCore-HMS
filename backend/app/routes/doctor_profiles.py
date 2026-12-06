from fastapi import APIRouter, Depends, HTTPException, status, Request
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from datetime import datetime, timezone

from app.models.doctor_profile import (
    DoctorProfileCreate,
    DoctorProfileResponse,
    DoctorProfileUpdate
)

from app.core.database import (
    doctor_profiles_collection,
    users_collection,
    hospitals_collection,
    departments_collection
)

from app.core.dependencies import require_permission,require_hospital_access
from app.core.audit import create_audit_log

router = APIRouter(prefix="/doctor-profiles", tags=["Doctor Profiles"])


@router.post(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorProfileResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_doctor_profile(
    hospital_id: str,
    doctor_id: str,
    profile_data: DoctorProfileCreate,
    request: Request,
    current_user: dict = Depends(require_permission("staff:manage"))
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or doctor ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    doctor_object_id = ObjectId(doctor_id)

    if current_user.get("role") == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(str(user_hospital_id)) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage doctors in another hospital"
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

    doctor = await users_collection.find_one({
        "_id": doctor_object_id,
        "role": "doctor",
        "account_status": "active",
        "hospital_id": hospital_object_id
    })

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active doctor not found in this hospital"
        )

    department_ids = []

    for department_id in profile_data.department_ids:
        if not ObjectId.is_valid(str(department_id)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid department ID"
            )

        department_ids.append(ObjectId(str(department_id)))

    if len(department_ids) != len(set(department_ids)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate department IDs are not allowed"
        )

    departments = await departments_collection.find({
        "_id": {"$in": department_ids},
        "hospital_id": hospital_object_id,
        "status": "active"
    }).to_list(length=len(department_ids))

    if len(departments) != len(department_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more departments are invalid, inactive, or belong to another hospital"
        )

    now = datetime.now(timezone.utc)

    profile_document = {
        "user_id": doctor_object_id,
        "hospital_id": hospital_object_id,
        "department_ids": department_ids,
        "specialization": profile_data.specialization,
        "qualification": profile_data.qualification,
        "license_number": profile_data.license_number,
        "experience_years": profile_data.experience_years,
        "created_at": now,
        "updated_at": now
    }

    try:
        result = await doctor_profiles_collection.insert_one(profile_document)

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A doctor profile or license number already exists in this hospital"
        )

    profile_document["_id"] = result.inserted_id

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="CREATE",
        resource="doctor_profile",
        resource_id=str(result.inserted_id),
        request=request,
        details={
            "hospital_id": str(hospital_object_id),
            "doctor_id": str(doctor_object_id)
        }
    )

    return profile_document

@router.get(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorProfileResponse
)
async def get_doctor_profile(
    hospital_id: str,
    doctor_id: str,
    current_user: dict = Depends(require_hospital_access())
):
    if not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid doctor ID"
        )

    if current_user.get("role") not in {
        "super_admin",
        "hospital_admin",
        "doctor"
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view doctor profiles"
        )

    doctor_object_id = ObjectId(doctor_id)
    hospital_object_id = ObjectId(hospital_id)

    if current_user.get("role") == "doctor":
        if current_user["_id"] != doctor_object_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view your own doctor profile"
            )

    profile = await doctor_profiles_collection.find_one({
        "user_id": doctor_object_id,
        "hospital_id": hospital_object_id
    })

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    return profile

@router.patch(
    "/{hospital_id}/{doctor_id}",
    response_model=DoctorProfileResponse
)
async def update_doctor_profile(
    hospital_id: str,
    doctor_id: str,
    profile_data: DoctorProfileUpdate,
    request: Request,
    current_user: dict = Depends(require_permission("staff:manage"))
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or doctor ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    doctor_object_id = ObjectId(doctor_id)

    if current_user.get("role") == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(str(user_hospital_id)) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage doctors in another hospital"
            )

    update_data = profile_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided"
        )

    if any(value is None for value in update_data.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Profile fields cannot be null"
        )

    update_data["updated_at"] = datetime.now(timezone.utc)

    try:
        result = await doctor_profiles_collection.update_one(
            {
                "user_id": doctor_object_id,
                "hospital_id": hospital_object_id
            },
            {"$set": update_data}
        )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This license number is already registered in this hospital"
        )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="UPDATE",
        resource="doctor_profile",
        resource_id=str(doctor_object_id),
        request=request,
        details={
            "hospital_id": str(hospital_object_id),
            "updated_fields": list(update_data.keys())
        }
    )

    updated_profile = await doctor_profiles_collection.find_one({
        "user_id": doctor_object_id,
        "hospital_id": hospital_object_id
    })

    return updated_profile