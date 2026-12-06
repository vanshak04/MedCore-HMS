from fastapi import APIRouter, Depends, HTTPException, status, Request
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from datetime import datetime, timezone

from app.models.department import (
    DepartmentCreate,
    DepartmentResponse,
    DepartmentUpdate
)

from app.core.database import (
    departments_collection,
    hospitals_collection,
    client
)

from app.core.dependencies import require_permission, require_hospital_access
from app.core.audit import create_audit_log

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.post(
    "/{hospital_id}",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_department(
    hospital_id: str,
    department_data: DepartmentCreate,
    request: Request,
    current_user: dict = Depends(require_permission("departments:manage"))
):
    if not ObjectId.is_valid(hospital_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital ID"
        )

    hospital_object_id = ObjectId(hospital_id)

    if current_user.get("role") == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(user_hospital_id) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage departments in another hospital"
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

    now = datetime.now(timezone.utc)

    department_document = {
        "hospital_id": hospital_object_id,
        "name": department_data.name,
        "description": department_data.description,
        "status": "active",
        "created_by": current_user["_id"],
        "created_at": now,
        "updated_at": now
    }

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                result = await departments_collection.insert_one(
                    department_document,
                    session=session
                )

                await create_audit_log(
                    user_id=str(current_user["_id"]),
                    action="CREATE",
                    resource="department",
                    resource_id=str(result.inserted_id),
                    request=request,
                    details={
                        "hospital_id": str(hospital_object_id),
                        "department_name": department_data.name
                    },
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A department with this name already exists in this hospital"
        )

    department_document["_id"] = result.inserted_id

    return department_document

@router.get(
    "/{hospital_id}",
    response_model=list[DepartmentResponse]
)
async def get_departments(
    hospital_id: str,
    current_user: dict = Depends(require_hospital_access())
):
    if current_user.get("role") not in {
        "super_admin",
        "hospital_admin",
        "doctor",
        "nurse",
        "receptionist",
        "lab_technician",
        "pharmacist",
        "radiology_technician",
        "radiologist"
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view departments"
        )

    hospital_object_id = ObjectId(hospital_id)

    departments = await departments_collection.find({
        "hospital_id": hospital_object_id,
        "status": "active"
    }).sort("name", 1).to_list(length=100)

    return departments

@router.patch("/{hospital_id}/{department_id}", response_model=DepartmentResponse)
async def update_department(
    hospital_id: str,
    department_id: str,
    department_data: DepartmentUpdate,
    request: Request,
    current_user: dict = Depends(require_permission("departments:manage"))
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(department_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or department ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    department_object_id = ObjectId(department_id)

    if current_user.get("role") == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(user_hospital_id) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage departments in another hospital"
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

    update_data = department_data.model_dump(exclude_unset=True)

    if "name" in update_data and update_data["name"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Department name cannot be null"
        )
    
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided"
        )

    update_data["updated_at"] = datetime.now(timezone.utc)

    try:
        result = await departments_collection.update_one(
            {
                "_id": department_object_id,
                "hospital_id": hospital_object_id,
                "status": "active"
            },
            {"$set": update_data}
        )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A department with this name already exists in this hospital"
        )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Department not found"
        )

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="UPDATE",
        resource="department",
        resource_id=str(department_object_id),
        request=request,
        details={"updated_fields": list(update_data.keys())}
    )

    updated_department = await departments_collection.find_one({
        "_id": department_object_id,
        "hospital_id": hospital_object_id
    })

    return updated_department

@router.patch("/{hospital_id}/{department_id}/deactivate")
async def deactivate_department(
    hospital_id: str,
    department_id: str,
    request: Request,
    current_user: dict = Depends(require_permission("departments:manage"))
):
    if not ObjectId.is_valid(hospital_id) or not ObjectId.is_valid(department_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or department ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    department_object_id = ObjectId(department_id)

    if current_user.get("role") == "hospital_admin":
        user_hospital_id = current_user.get("hospital_id")

        if (
            not user_hospital_id
            or not ObjectId.is_valid(str(user_hospital_id))
            or ObjectId(user_hospital_id) != hospital_object_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage departments in another hospital"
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

    now = datetime.now(timezone.utc)

    result = await departments_collection.update_one(
        {
            "_id": department_object_id,
            "hospital_id": hospital_object_id,
            "status": "active"
        },
        {
            "$set": {
                "status": "inactive",
                "updated_at": now
            }
        }
    )

    if result.modified_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active department not found"
        )

    await create_audit_log(
        user_id=str(current_user["_id"]),
        action="DEACTIVATE",
        resource="department",
        resource_id=str(department_object_id),
        request=request,
        details={
            "hospital_id": str(hospital_object_id)
        }
    )

    return {
        "message": "Department deactivated successfully",
        "department_id": str(department_object_id)
    }
