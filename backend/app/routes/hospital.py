from fastapi import APIRouter, Depends, HTTPException, status, Request
from bson import ObjectId
from bson.errors import InvalidId
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError

from app.models.hospital import HospitalCreate, HospitalInDB, HospitalResponse,StaffAssignmentRequest,HospitalRegistrationRequest
from app.models.user import UserInDB
from app.core.database import hospitals_collection, users_collection, client
from app.core.dependencies import require_permission, require_hospital_access
from app.core.audit import create_audit_log
from app.core.security import (
    hash_password,
    create_email_verification_token
)
from app.core.email import send_verification_email


router = APIRouter(prefix="/hospitals", tags=["Hospitals"])

@router.get("/public/registration-options")
async def get_registration_hospitals():
    cursor = hospitals_collection.find(
        {"status": "active"},
        {
            "_id": 1,
            "name": 1,
            "address": 1
        }
    ).sort("name", 1)

    hospitals = []

    async for hospital in cursor:
        hospitals.append({
            "id": str(hospital["_id"]),
            "name": hospital["name"],
            "address": hospital.get("address", "")
        })

    return {
        "hospitals": hospitals
    }
    

@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_hospital(
    registration: HospitalRegistrationRequest,
    request: Request
):
    now = datetime.now(timezone.utc)

    hospital_data = registration.hospital
    admin_data = registration.admin

    normalized_email = admin_data.email.lower().strip()
    normalized_registration = hospital_data.registration_number.upper().strip()

    existing_user = await users_collection.find_one({
        "email": normalized_email
    })

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrator email is already registered"
        )

    existing_hospital = await hospitals_collection.find_one({
        "registration_number": normalized_registration
    })

    if existing_hospital:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hospital registration number already exists"
        )

    hospital_id = ObjectId()
    admin_id = ObjectId()

    hospital_document = {
        "_id": hospital_id,
        "name": hospital_data.name,
        "registration_number": normalized_registration,
        "email": hospital_data.email.lower().strip(),
        "phone_number": hospital_data.phone_number,
        "address": hospital_data.address,
        "status": "pending",
        "created_by": admin_id,
        "created_at": now,
        "updated_at": now
    }

    admin_user = UserInDB(
        _id=admin_id,
        full_name=admin_data.full_name,
        email=normalized_email,
        phone_number=admin_data.phone_number,
        password_hash=hash_password(admin_data.password),
        role="hospital_admin",
        hospital_id=hospital_id,
        account_status="active",
        created_at=now,
        updated_at=now
    )

    admin_document = admin_user.model_dump(
        by_alias=True,
        exclude_none=True
    )

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                await hospitals_collection.insert_one(
                    hospital_document,
                    session=session
                )

                await users_collection.insert_one(
                    admin_document,
                    session=session
                )

                await create_audit_log(
                    user_id=str(admin_id),
                    action="HOSPITAL_REGISTRATION",
                    resource="hospital",
                    resource_id=str(hospital_id),
                    request=request,
                    details={
                        "event": "hospital_registration_submitted",
                        "status": "pending",
                        "admin_id": str(admin_id)
                    },
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hospital registration number or administrator email already exists"
        )

    email_sent = False

    try:
        otp = await create_email_verification_token(admin_id)
        await send_verification_email(normalized_email, otp)
        email_sent = True
    except Exception:
        email_sent = False

    return {
        "message": (
            "Hospital registration submitted successfully. Verify your email and wait for hospital approval."
            if email_sent
            else "Hospital registration was saved, but the verification email could not be sent. Please try resending it."
        ),
        "hospital_id": str(hospital_id),
        "admin_id": str(admin_id),
        "hospital_status": "pending",
        "email_verification_required": True,
        "email_sent": email_sent
    }
    
@router.post("/", response_model=HospitalResponse, status_code=status.HTTP_201_CREATED)
async def create_hospital(
    hospital_data: HospitalCreate,
    request: Request,
    current_user: dict = Depends(require_permission("hospitals:create"))
):
    now = datetime.now(timezone.utc)

    new_hospital = HospitalInDB(
        name=hospital_data.name,
        registration_number=hospital_data.registration_number,
        email=hospital_data.email,
        phone_number=hospital_data.phone_number,
        address=hospital_data.address,
        created_by=str(current_user["_id"]),
        created_at=now,
        updated_at=now
    )

    hospital_document = new_hospital.model_dump(
        by_alias=True,
        exclude_none=True
    )
    hospital_document.pop("_id", None)

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                result = await hospitals_collection.insert_one(
                    hospital_document,
                    session=session
                )

                await create_audit_log(
                    user_id=str(current_user["_id"]),
                    action="CREATE",
                    resource="hospital",
                    resource_id=str(result.inserted_id),
                    request=request,
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hospital registration number already exists"
        )

    hospital_document["_id"] = result.inserted_id

    return hospital_document

@router.patch("/{hospital_id}/verify", response_model=HospitalResponse)
async def verify_hospital(
    hospital_id: str,
    request: Request,
    current_user: dict = Depends(require_permission("hospitals:manage"))
):
    if not ObjectId.is_valid(hospital_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital ID"
        )

    hospital_object_id = ObjectId(hospital_id)
    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async with await session.start_transaction():
            result = await hospitals_collection.update_one(
                {
                    "_id": hospital_object_id,
                    "status": "pending"
                },
                {
                    "$set": {
                        "status": "active",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                hospital = await hospitals_collection.find_one(
                    {"_id": hospital_object_id},
                    session=session
                )

                if hospital is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Hospital not found"
                    )

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Hospital is not awaiting verification"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="VERIFY",
                resource="hospital",
                resource_id=str(hospital_object_id),
                request=request,
                session=session
            )

    verified_hospital = await hospitals_collection.find_one(
        {"_id": hospital_object_id}
    )

    return verified_hospital

@router.post("/{hospital_id}/staff", status_code=status.HTTP_200_OK)
async def assign_hospital_staff(
    hospital_id: str,
    staff_data: StaffAssignmentRequest,
    request: Request,
    current_user: dict = Depends(require_permission("staff:manage"))
):
    try:
        hospital_object_id = ObjectId(hospital_id)
        user_object_id = ObjectId(staff_data.user_id)
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital or user ID"
        )

    user_role = current_user.get("role")

    if user_role == "hospital_admin":
        if current_user.get("hospital_id") != hospital_object_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot manage staff in another hospital"
            )

        if staff_data.role == "hospital_admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hospital Admins cannot assign the Hospital Admin role"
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

    target_user = await users_collection.find_one({
        "_id": user_object_id,
        "account_status": "active",
        "email_verified_at": {"$ne": None},
        "role": "patient",
        "hospital_id": None
    })

    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Eligible user not found"
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async with await session.start_transaction():
            result = await users_collection.update_one(
                {
                    "_id": user_object_id,
                    "role": "patient",
                    "hospital_id": None,
                    "account_status": "active"
                },
                {
                    "$set": {
                        "role": staff_data.role,
                        "hospital_id": hospital_object_id,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="User has already been assigned or changed"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="ASSIGN_ROLE",
                resource="user",
                resource_id=str(user_object_id),
                request=request,
                details={
                    "assigned_role": staff_data.role,
                    "hospital_id": str(hospital_object_id)
                },
                session=session
            )

    return {
        "message": "Staff assigned successfully",
        "user_id": str(user_object_id),
        "hospital_id": str(hospital_object_id),
        "role": staff_data.role
    }

@router.get("/{hospital_id}/staff")
async def get_hospital_staff(
    hospital_id: str,
    current_user: dict = Depends(require_permission("staff:manage"))
):
    if not ObjectId.is_valid(hospital_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hospital ID"
        )

    hospital_object_id = ObjectId(hospital_id)

    if current_user.get("role") == "hospital_admin":
        if current_user.get("hospital_id") != hospital_object_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot view staff from another hospital"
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

    staff_roles = [
        "doctor",
        "nurse",
        "receptionist",
        "lab_technician",
        "pharmacist",
        "accountant"
    ]

    cursor = users_collection.find(
        {
            "hospital_id": hospital_object_id,
            "role": {"$in": staff_roles}
        },
        {
            "_id": 1,
            "full_name": 1,
            "email": 1,
            "phone_number": 1,
            "role": 1,
            "account_status": 1,
            "created_at": 1
        }
    ).sort("full_name", 1)

    staff = []

    async for member in cursor:
        staff.append({
            "id": str(member["_id"]),
            "full_name": member.get("full_name", ""),
            "email": member.get("email", ""),
            "phone_number": member.get("phone_number", ""),
            "role": member.get("role", ""),
            "account_status": member.get("account_status", "unknown"),
            "created_at": member.get("created_at")
        })

    return {
        "staff": staff,
        "total": len(staff)
    }
       
@router.get("/{hospital_id}", response_model=HospitalResponse)
async def get_hospital(
    hospital_id: str,
    current_user: dict = Depends(require_hospital_access())
):
    if current_user.get("role") not in {"super_admin", "hospital_admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view hospital details"
        )

    hospital_object_id = ObjectId(hospital_id)

    hospital = await hospitals_collection.find_one({
        "_id": hospital_object_id,
        "status": "active"
    })

    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found"
        )

    return hospital