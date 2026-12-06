from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
import re
from app.models.patient import PatientCreate, PatientInDB, PatientResponse, PatientUpdate,PatientStaffAssignment
from app.core.database import patients_collection, client, users_collection
from app.core.dependencies import get_current_user
from app.core.audit import create_audit_log
from app.core.permissions import has_permission


router = APIRouter(prefix="/patients", tags=["Patients"])

def serialize_mongo_value(value):
    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, dict):
        return {
            key: serialize_mongo_value(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            serialize_mongo_value(item)
            for item in value
        ]

    return value

@router.post("/", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    patient_data: PatientCreate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "patients:create"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to register patients"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    now = datetime.now(timezone.utc)

    patient_number = f"PAT-{now.strftime('%Y%m%d%H%M%S%f')}"

    new_patient = PatientInDB(
        hospital_id=hospital_id,
        patient_number=patient_number,
        full_name=patient_data.full_name,
        date_of_birth=patient_data.date_of_birth,
        gender=patient_data.gender,
        blood_group=patient_data.blood_group,
        phone_number=patient_data.phone_number,
        email=patient_data.email,
        address=patient_data.address,
        emergency_contact=patient_data.emergency_contact,
        created_at=now,
        updated_at=now
    )

    patient_document = new_patient.model_dump(
        by_alias=True,
        exclude_none=True,
    )
    
    patient_document["date_of_birth"] = new_patient.date_of_birth.isoformat()
    patient_document["hospital_id"] = hospital_id

    patient_document.pop("_id", None)

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():

                result = await patients_collection.insert_one(
                    patient_document,
                    session=session
                )

                await create_audit_log(
                    user_id=str(current_user["_id"]),
                    action="CREATE",
                    resource="patient",
                    resource_id=str(result.inserted_id),
                    request=request,
                    details={
                        "hospital_id": str(hospital_id),
                        "patient_number": patient_number
                    },
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Patient registration conflict"
        )
    patient_document["_id"] = result.inserted_id
        

    return patient_document

@router.get("/")
async def get_patients(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not (
        has_permission(user_role, "patients:read")
        or has_permission(user_role, "patients:read:assigned")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view patients"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    skip = (page - 1) * limit

    query = {
        "hospital_id": hospital_id,
        "is_deleted": False
    }
    if has_permission(user_role, "patients:read:assigned"):
        query["assigned_staff_ids"] = current_user["_id"]
    
    if search:
        safe_search = re.escape(search)
        
        query["$or"] = [
            {"full_name": {"$regex": safe_search, "$options": "i"}},
            {"patient_number": {"$regex": safe_search, "$options": "i"}},
            {"phone_number": {"$regex": safe_search, "$options": "i"}}
        ]

    total = await patients_collection.count_documents(query)

    cursor = patients_collection.find(query).sort(
        [
            ("created_at", -1),
            ("_id", -1)
        ]
    ).skip(skip).limit(limit)

    
    patients = await cursor.to_list(length=limit)

    total_pages = (total + limit - 1) // limit

    return {
        "patients": [
            serialize_mongo_value(patient)
            for patient in patients
        ],
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": total_pages
    }
    


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: str,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not (
        has_permission(user_role, "patients:read")
        or has_permission(user_role, "patients:read:assigned")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view patients"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(patient_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID"
        )

    patient_query = {
        "_id": ObjectId(patient_id),
        "hospital_id": hospital_id,
        "is_deleted": False
    }

    if has_permission(user_role, "patients:read:assigned"):
        patient_query["assigned_staff_ids"] = current_user["_id"]

    patient = await patients_collection.find_one(patient_query)

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )

    return patient

@router.patch("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: str,
    patient_data: PatientUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "patients:update"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update patients"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(patient_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID"
        )

    update_data = patient_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided"
        )

    if "date_of_birth" in update_data and update_data["date_of_birth"] is not None:
        update_data["date_of_birth"] = update_data["date_of_birth"].isoformat()

   
    updated_at = datetime.now(timezone.utc)

    update_data["updated_at"] = updated_at

    async with client.start_session() as session:
        async with await session.start_transaction():

            result = await patients_collection.update_one(
                {
                    "_id": ObjectId(patient_id),
                    "hospital_id": hospital_id,
                    "is_deleted": False
                },
                {
                    "$set": update_data
                },
                session=session
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="UPDATE",
                resource="patient",
                resource_id=patient_id,
                request=request,
                details={
                    "hospital_id": str(hospital_id),
                    "updated_fields": list(update_data.keys())
                },
                session=session
            )

            updated_patient = await patients_collection.find_one(
                {
                    "_id": ObjectId(patient_id),
                    "hospital_id": hospital_id,
                    "is_deleted": False
                },
                session=session
            )

    return updated_patient

@router.delete("/{patient_id}")
async def delete_patient(
    patient_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "patients:delete"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete patients"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(patient_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID"
        )

    patient_object_id = ObjectId(patient_id)
    deleted_at = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async with await session.start_transaction():

            result = await patients_collection.update_one(
                {
                    "_id": patient_object_id,
                    "hospital_id": hospital_id,
                    "is_deleted": False
                },
                {
                    "$set": {
                        "is_deleted": True,
                        "deleted_at": deleted_at
                    }
                },
                session=session
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="DELETE",
                resource="patient",
                resource_id=patient_id,
                request=request,
                details={
                    "hospital_id": str(hospital_id),
                    "deleted_at": deleted_at.isoformat()
                },
                session=session
            )

    return {"message": "Patient record archived successfully"}

@router.post("/{patient_id}/assign-staff")
async def assign_staff_to_patient(
    patient_id: str,
    assignment: PatientStaffAssignment,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    
    if not has_permission(user_role, "staff:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to assign staff"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    
    if not ObjectId.is_valid(patient_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID"
        )

    if not ObjectId.is_valid(assignment.staff_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid staff user ID"
        )

    patient_object_id = ObjectId(patient_id)
    staff_object_id = ObjectId(assignment.staff_user_id)

    async with client.start_session() as session:
        async with await session.start_transaction():

            
            patient = await patients_collection.find_one(
                {
                    "_id": patient_object_id,
                    "hospital_id": hospital_id,
                    "is_deleted": False
                },
                session=session
            )

            if patient is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found"
                )

            
            staff = await users_collection.find_one(
                {
                    "_id": staff_object_id,
                    "hospital_id": hospital_id,
                    "role": {"$in": ["doctor", "nurse"]}
                },
                session=session
            )

            if staff is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Doctor or nurse not found in your hospital"
                )

            
            result = await patients_collection.update_one(
                {
                    "_id": patient_object_id,
                    "hospital_id": hospital_id,
                    "is_deleted": False
                },
                {
                    "$addToSet": {
                        "assigned_staff_ids": staff_object_id
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                return {
                    "message": "Staff member is already assigned to this patient"
                }

            
            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="ASSIGN_STAFF",
                resource="patient",
                resource_id=patient_id,
                request=request,
                details={
                    "hospital_id": str(hospital_id),
                    "staff_user_id": assignment.staff_user_id,
                    "staff_role": staff["role"]
                },
                session=session
            )

    return {
        "message": "Staff member assigned successfully",
        "patient_id": patient_id,
        "staff_user_id": assignment.staff_user_id
    }
    
@router.delete("/{patient_id}/assign-staff/{staff_user_id}")
async def unassign_staff_from_patient(
    patient_id: str,
    staff_user_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "staff:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to unassign staff"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(patient_id) or not ObjectId.is_valid(staff_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient or staff ID"
        )

    patient_object_id = ObjectId(patient_id)
    staff_object_id = ObjectId(staff_user_id)

    async with client.start_session() as session:
        async with await session.start_transaction():

            result = await patients_collection.update_one(
                {
                    "_id": patient_object_id,
                    "hospital_id": hospital_id,
                    "is_deleted": False,
                    "assigned_staff_ids": staff_object_id
                },
                {
                    "$pull": {
                        "assigned_staff_ids": staff_object_id
                    }
                },
                session=session
            )

            if result.matched_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found or staff member is not assigned"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="UNASSIGN_STAFF",
                resource="patient",
                resource_id=patient_id,
                request=request,
                details={
                    "hospital_id": str(hospital_id),
                    "staff_user_id": staff_user_id
                },
                session=session
            )

    return {
        "message": "Staff member unassigned successfully",
        "patient_id": patient_id,
        "staff_user_id": staff_user_id
    }