from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError
from app.core.database import wards_collection,beds_collection

from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.ward import WardCreate
from app.models.bed import BedCreate,BedStatusUpdate
from app.core.audit import create_audit_log



router = APIRouter(prefix="/wards-beds", tags=["Wards & Beds"])

    
def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid ID")
    return ObjectId(value)


@router.post("/wards", status_code=status.HTTP_201_CREATED)
async def create_ward(
    ward_data: WardCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "nurse":
        raise HTTPException(status_code=403, detail="Only nurses can manage wards")

    if not has_permission(current_user["role"], "wards:manage"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    ward_document = {
        "hospital_id": hospital_id,
        **ward_data.model_dump(),
        "created_at": now,
        "updated_at": now
    }

    result = await wards_collection.insert_one(ward_document)

    ward_document["_id"] = result.inserted_id

    await create_audit_log(
        user_id=current_user["_id"],
        action="ward_created",
        resource_type="ward",
        resource_id=result.inserted_id
    )

    return {
        "id": str(result.inserted_id),
        **ward_data.model_dump(),
        "hospital_id": str(hospital_id),
        "created_at": now
    }


@router.get("/wards")
async def get_wards(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] not in ["nurse", "hospital_admin"]:
        raise HTTPException(status_code=403, detail="Permission denied")

    if not (
        has_permission(current_user["role"], "wards:manage")
        or has_permission(current_user["role"], "beds:manage")
    ):
        raise HTTPException(status_code=403, detail="Permission denied")
    
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    wards = await wards_collection.find({
        "hospital_id": hospital_id
    }).to_list(length=100)

    return [
        {
            "id": str(ward["_id"]),
            "hospital_id": str(ward["hospital_id"]),
            "ward_name": ward["ward_name"],
            "ward_type": ward["ward_type"],
            "floor": ward["floor"],
            "description": ward.get("description"),
            "created_at": ward["created_at"],
            "updated_at": ward["updated_at"]
        }
        for ward in wards
    ]


@router.post("/beds", status_code=status.HTTP_201_CREATED)
async def create_bed(
    bed_data: BedCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "hospital_admin":
        raise HTTPException(status_code=403, detail="Only hospital admins can manage beds")

    if not has_permission(current_user["role"], "beds:manage"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    ward = await wards_collection.find_one({
        "_id": bed_data.ward_id,
        "hospital_id": hospital_id
    })

    if not ward:
        raise HTTPException(status_code=404, detail="Ward not found")

    existing_bed = await beds_collection.find_one({
        "hospital_id": hospital_id,
        "ward_id": bed_data.ward_id,
        "bed_number": bed_data.bed_number
    })

    if existing_bed:
        raise HTTPException(status_code=409, detail="Bed number already exists in this ward")

    now = datetime.now(timezone.utc)

    bed_document = {
        "hospital_id": hospital_id,
        **bed_data.model_dump(),
        "status": "available",
        "created_at": now,
        "updated_at": now
    }

    try:
        result = await beds_collection.insert_one(bed_document)

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bed number already exists in this ward"
        )

    await create_audit_log(
        user_id=current_user["_id"],
        action="bed_created",
        resource_type="bed",
        resource_id=result.inserted_id
    )

    return {
        "id": str(result.inserted_id),
        "hospital_id": str(hospital_id),
        "ward_id": str(bed_data.ward_id),
        "bed_number": bed_data.bed_number,
        "bed_type": bed_data.bed_type,
        "status": "available",
        "created_at": now
    }


@router.get("/beds")
async def get_beds(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] not in ["hospital_admin", "nurse"]:
        raise HTTPException(status_code=403, detail="Permission denied")

    if not (
        has_permission(current_user["role"], "wards:manage")
        or has_permission(current_user["role"], "beds:manage")
    ):
        raise HTTPException(status_code=403, detail="Permission denied")
    
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    beds = await beds_collection.find({
        "hospital_id": hospital_id
    }).to_list(length=100)

    return [
        {
            "id": str(bed["_id"]),
            "hospital_id": str(bed["hospital_id"]),
            "ward_id": str(bed["ward_id"]),
            "bed_number": bed["bed_number"],
            "bed_type": bed["bed_type"],
            "status": bed["status"],
            "created_at": bed["created_at"],
            "updated_at": bed["updated_at"]
        }
        for bed in beds
    ]

@router.patch("/beds/{bed_id}/status")
async def update_bed_status(
    bed_id: str,
    status_data: BedStatusUpdate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] not in ["hospital_admin", "nurse"]:
        raise HTTPException(status_code=403, detail="Permission denied")

    if current_user["role"] == "hospital_admin":
        if not has_permission(current_user["role"], "beds:manage"):
            raise HTTPException(status_code=403, detail="Permission denied")

    if current_user["role"] == "nurse":
        if not has_permission(current_user["role"], "wards:manage"):
            raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    bed_id = validate_object_id(bed_id)

    result = await beds_collection.update_one(
        {
            "_id": bed_id,
            "hospital_id": hospital_id
        },
        {
            "$set": {
                "status": status_data.status,
                "updated_at": datetime.now(timezone.utc)
            }
        }
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Bed not found")

    await create_audit_log(
        user_id=current_user["_id"],
        action="bed_status_updated",
        resource_type="bed",
        resource_id=bed_id,
        details={"new_status": status_data.status}
    )

    return {
        "message": "Bed status updated successfully",
        "bed_id": str(bed_id),
        "status": status_data.status
    }