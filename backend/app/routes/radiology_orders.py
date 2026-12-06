from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import (
    radiology_orders_collection,
    patients_collection,
    encounters_collection,
    client
)
from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.radiology_order import (
    RadiologyOrderCreate,
    RadiologyReportCreate
)
from app.core.audit import create_audit_log
from app.core.notification_service import create_notification
import logging


logger = logging.getLogger(__name__)


async def notify_radiology_report_approved(order: dict):
    recipients = {order["doctor_id"]}

    try:
        patient = await patients_collection.find_one(
            {
                "_id": order["patient_id"],
                "hospital_id": order["hospital_id"],
                "is_deleted": False
            },
            {"user_id": 1}
        )

        if patient and patient.get("user_id"):
            recipients.add(patient["user_id"])

        for recipient_id in recipients:
            try:
                await create_notification(
                    hospital_id=order["hospital_id"],
                    recipient_id=recipient_id,
                    notification_type="radiology_report_approved",
                    title="Radiology Report Approved",
                    message="Your radiology report has been reviewed and approved.",
                    data={
                        "radiology_order_id": str(order["_id"]),
                        "patient_id": str(order["patient_id"]),
                        "encounter_id": str(order["encounter_id"])
                    },
                    dedupe_key=f"radiology-order:{order['_id']}:approved:{recipient_id}"
                )
            except Exception:
                logger.exception(
                    "Failed to notify user %s about approved radiology order %s",
                    recipient_id,
                    order.get("_id")
                )
    except Exception:
        logger.exception(
            "Failed to prepare notifications for approved radiology order %s",
            order.get("_id")
        )


router = APIRouter(
    prefix="/radiology-orders",
    tags=["Radiology Orders"]
)


def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid ID")

    return ObjectId(value)


def serialize_radiology_order(order: dict):
    return {
        "id": str(order["_id"]),
        "hospital_id": str(order["hospital_id"]),
        "patient_id": str(order["patient_id"]),
        "encounter_id": str(order["encounter_id"]),
        "doctor_id": str(order["doctor_id"]),
        "imaging_type": order["imaging_type"],
        "body_part": order["body_part"],
        "clinical_indication": order["clinical_indication"],
        "priority": order["priority"],
        "contrast_required": order["contrast_required"],
        "special_instructions": order.get("special_instructions"),
        "status": order["status"],
       "report": (
            {
                **order["report"],
                "created_by": str(order["report"]["created_by"]),
                "approved_by": (
                    str(order["report"]["approved_by"])
                    if order["report"].get("approved_by")
                    else None
                )
            }
            if order.get("report")
            else None
        ),
        "created_at": order["created_at"],
        "updated_at": order["updated_at"]
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_radiology_order(
    order_data: RadiologyOrderCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can request imaging")

    if not has_permission(current_user["role"], "radiology_orders:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    patient = await patients_collection.find_one({
        "_id": order_data.patient_id,
        "hospital_id": hospital_id,
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    encounter = await encounters_collection.find_one({
        "_id": order_data.encounter_id,
        "patient_id": order_data.patient_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"],
        "status": "open"
    })

    if not encounter:
        raise HTTPException(status_code=404, detail="Open encounter not found")

    now = datetime.now(timezone.utc)

    order_document = {
        "hospital_id": hospital_id,
        "patient_id": order_data.patient_id,
        "encounter_id": order_data.encounter_id,
        "doctor_id": current_user["_id"],
        "imaging_type": order_data.imaging_type,
        "body_part": order_data.body_part,
        "clinical_indication": order_data.clinical_indication,
        "priority": order_data.priority,
        "contrast_required": order_data.contrast_required,
        "special_instructions": order_data.special_instructions,
        "status": "pending",
        "report": None,
        "created_at": now,
        "updated_at": now
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await radiology_orders_collection.insert_one(
                order_document,
                session=session
            )

            await create_audit_log(
                user_id=current_user["_id"],
                action="radiology_order_created",
                resource_type="radiology_order",
                resource_id=result.inserted_id,
                session=session
            )

    order_document["_id"] = result.inserted_id

    return serialize_radiology_order(order_document)


@router.get("/")
async def get_radiology_orders(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    order_status: str | None = None,
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    if role == "doctor":
        if not has_permission(role, "radiology_orders:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role in ["radiology_technician", "radiologist"]:
        required_permission = (
            "radiology_orders:read"
            if role == "radiology_technician"
            else "radiology_orders:read"
        )

        if not has_permission(role, required_permission):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {"hospital_id": hospital_id}

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    allowed_statuses = {
        "pending", "scheduled", "in_progress",
        "completed", "reported", "approved", "cancelled"
    }

    if order_status:
        if order_status not in allowed_statuses:
            raise HTTPException(status_code=400, detail="Invalid status")

        query["status"] = order_status

    skip = (page - 1) * limit

    cursor = radiology_orders_collection.find(query).sort(
        "created_at", -1
    ).skip(skip).limit(limit)

    orders = await cursor.to_list(length=limit)
    total = await radiology_orders_collection.count_documents(query)

    return {
        "items": [serialize_radiology_order(order) for order in orders],
        "total": total,
        "page": page,
        "limit": limit
    }


@router.get("/{order_id}")
async def get_radiology_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    order_id = validate_object_id(order_id)
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    if role == "doctor":
        if not has_permission(role, "radiology_orders:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": order_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role in ["radiology_technician", "radiologist"]:
        if not has_permission(role, "radiology_orders:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": order_id,
            "hospital_id": hospital_id
        }

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    order = await radiology_orders_collection.find_one(query)

    if not order:
        raise HTTPException(status_code=404, detail="Radiology order not found")

    return serialize_radiology_order(order)


@router.patch("/{order_id}/start")
async def start_radiology_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "radiology_technician":
        raise HTTPException(status_code=403, detail="Only radiology technicians can process imaging")

    if not has_permission(current_user["role"], "radiology:process"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await radiology_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": {"$in": ["pending", "scheduled"]}
                },
                {
                    "$set": {
                        "status": "in_progress",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Radiology order cannot be started"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="radiology_processing_started",
                resource_type="radiology_order",
                resource_id=order_id,
                session=session
            )

    order = await radiology_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_radiology_order(order)


@router.patch("/{order_id}/complete")
async def complete_radiology_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "radiology_technician":
        raise HTTPException(status_code=403, detail="Only radiology technicians can complete imaging")

    if not has_permission(current_user["role"], "radiology:process"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await radiology_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "in_progress"
                },
                {
                    "$set": {
                        "status": "completed",
                        "imaging_completed_at": now,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Radiology order cannot be completed"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="radiology_imaging_completed",
                resource_type="radiology_order",
                resource_id=order_id,
                session=session
            )

    order = await radiology_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_radiology_order(order)


@router.post("/{order_id}/report")
async def create_radiology_report(
    order_id: str,
    report_data: RadiologyReportCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "radiologist":
        raise HTTPException(status_code=403, detail="Only radiologists can create reports")

    if not has_permission(current_user["role"], "radiology_reports:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    report = {
        "findings": report_data.findings,
        "impression": report_data.impression,
        "recommendations": report_data.recommendations,
        "created_by": current_user["_id"],
        "created_at": now,
        "approved_by": None,
        "approved_at": None
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await radiology_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "completed",
                    "report": None
                },
                {
                    "$set": {
                        "report": report,
                        "status": "reported",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Report cannot be created for this order"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="radiology_report_created",
                resource_type="radiology_order",
                resource_id=order_id,
                session=session
            )

    order = await radiology_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_radiology_order(order)


@router.patch("/{order_id}/approve")
async def approve_radiology_report(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "radiologist":
        raise HTTPException(status_code=403, detail="Only radiologists can approve reports")

    if not has_permission(current_user["role"], "radiology_reports:approve"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await radiology_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "reported",
                    "report": {"$ne": None}
                },
                {
                    "$set": {
                        "status": "approved",
                        "report.approved_by": current_user["_id"],
                        "report.approved_at": now,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Radiology report cannot be approved"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="radiology_report_approved",
                resource_type="radiology_order",
                resource_id=order_id,
                session=session
            )

    order = await radiology_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    await notify_radiology_report_approved(order)

    return serialize_radiology_order(order)
