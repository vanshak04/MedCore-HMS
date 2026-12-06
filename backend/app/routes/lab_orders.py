from datetime import datetime, timezone
import copy
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import lab_orders_collection,patients_collection,encounters_collection,client

from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.lab_order import LabOrderCreate, LabResultCreate
from app.core.audit import create_audit_log

from app.core.notification_service import create_notification

import logging


router = APIRouter(prefix="/lab-orders", tags=["Lab Orders"])
logger = logging.getLogger(__name__)


async def notify_lab_report_approved(order: dict):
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
                    notification_type="lab_report_approved",
                    title="Lab Report Approved",
                    message="A lab report has been reviewed and approved.",
                    data={
                        "lab_order_id": str(order["_id"]),
                        "patient_id": str(order["patient_id"]),
                        "encounter_id": str(order["encounter_id"])
                    },
                    dedupe_key=f"lab-order:{order['_id']}:approved:{recipient_id}"
                )
            except Exception:
                logger.exception(
                    "Failed to notify user %s about approved lab order %s",
                    recipient_id,
                    order.get("_id")
                )
    except Exception:
        logger.exception(
            "Failed to prepare notifications for approved lab order %s",
            order.get("_id")
        )

def validate_object_id(value:str):
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid ID")

    return ObjectId(value)


def serialize_lab_order(order: dict):
    return {
        "id": str(order["_id"]),
        "hospital_id": str(order["hospital_id"]),
        "patient_id": str(order["patient_id"]),
        "encounter_id": str(order["encounter_id"]),
        "doctor_id": str(order["doctor_id"]),
        "tests": order["tests"],
        "clinical_notes": order.get("clinical_notes"),
        "priority": order["priority"],
        "status": order["status"],
        "approved_by": str(order["approved_by"]) if order.get("approved_by") else None,
        "approved_at": order.get("approved_at"),
        "created_at": order["created_at"],
        "updated_at": order["updated_at"]
    }


def get_lab_order_query(order_id, current_user):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    if role == "doctor":
        if not has_permission(role, "lab_orders:create"):
            raise HTTPException(status_code=403, detail="Permission denied")

        return {
            "_id": order_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    if role == "lab_technician":
        if not has_permission(role, "lab_orders:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        return {
            "_id": order_id,
            "hospital_id": hospital_id
        }

    raise HTTPException(status_code=403, detail="Permission denied")


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_lab_order(
    order_data: LabOrderCreate,
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]

    if role != "doctor" or not has_permission(role, "lab_orders:create"):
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
        "tests": [
            {
                **test.model_dump(),
                "result": None,
                "unit": None,
                "reference_range": None,
                "interpretation": None,
                "result_entered_at": None
            }
            for test in order_data.tests
        ],
        "clinical_notes": order_data.clinical_notes,
        "priority": order_data.priority,
        "status": "pending",
        "created_at": now,
        "updated_at": now
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await lab_orders_collection.insert_one(
                order_document,
                session=session
            )

            await create_audit_log(
                user_id=current_user["_id"],
                action="lab_order_created",
                resource_type="lab_order",
                resource_id=result.inserted_id,
                details={
                    "patient_id": str(order_data.patient_id),
                    "encounter_id": str(order_data.encounter_id)
                },
                session=session
            )

    order_document["_id"] = result.inserted_id

    return serialize_lab_order(order_document)


@router.get("/")
async def get_lab_orders(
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
        if not has_permission(role, "lab_orders:create"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role == "lab_technician":
        if not has_permission(role, "lab_orders:read"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {"hospital_id": hospital_id}

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    allowed_statuses = {
        "pending", "in_progress", "completed", "approved", "cancelled"
    }

    if order_status:
        if order_status not in allowed_statuses:
            raise HTTPException(status_code=400, detail="Invalid order status")

        query["status"] = order_status

    skip = (page - 1) * limit

    cursor = lab_orders_collection.find(query).sort(
        "created_at", -1
    ).skip(skip).limit(limit)

    orders = await cursor.to_list(length=limit)
    total = await lab_orders_collection.count_documents(query)

    return {
        "items": [serialize_lab_order(order) for order in orders],
        "total": total,
        "page": page,
        "limit": limit
    }


@router.get("/{order_id}")
async def get_lab_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    order_id = validate_object_id(order_id)
    query = get_lab_order_query(order_id, current_user)

    order = await lab_orders_collection.find_one(query)

    if not order:
        raise HTTPException(status_code=404, detail="Lab order not found")

    return serialize_lab_order(order)


@router.patch("/{order_id}/start")
async def start_lab_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "lab_technician":
        raise HTTPException(status_code=403, detail="Only lab technicians can process orders")

    if not has_permission(current_user["role"], "lab_orders:read"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await lab_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "pending"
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
                    detail="Lab order cannot be started"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="lab_order_started",
                resource_type="lab_order",
                resource_id=order_id,
                session=session
            )

    order = await lab_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_lab_order(order)


@router.post("/{order_id}/results")
async def add_lab_result(
    order_id: str,
    result_data: LabResultCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "lab_technician":
        raise HTTPException(status_code=403, detail="Only lab technicians can enter results")

    if not has_permission(current_user["role"], "lab_results:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    order = await lab_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id,
        "status": "in_progress"
    })

    if not order:
        raise HTTPException(status_code=404, detail="Processing lab order not found")

    original_tests = copy.deepcopy(order["tests"])
    tests = copy.deepcopy(order["tests"])
    index = result_data.test_index

    if index >= len(tests):
        raise HTTPException(status_code=404, detail="Test not found")

    if tests[index].get("result") is not None:
        raise HTTPException(status_code=409, detail="Result already entered for this test")

    now = datetime.now(timezone.utc)

    tests[index].update({
        "result": result_data.result,
        "unit": result_data.unit,
        "reference_range": result_data.reference_range,
        "interpretation": result_data.interpretation,
        "result_entered_at": now
    })

    all_results_entered = all(
        test.get("result") is not None for test in tests
    )

    new_status = "completed" if all_results_entered else "in_progress"

    async with await client.start_session() as session:
        async with session.start_transaction():
            update_result = await lab_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "in_progress",
                    "tests": original_tests,
                    f"tests.{index}.result": None
                },
                {
                    "$set": {
                        "tests": tests,
                        "status": new_status,
                        "updated_at": now
                    }
                },
                session=session
            )

            if update_result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Order changed. Please reload and retry"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="lab_result_recorded",
                resource_type="lab_order",
                resource_id=order_id,
                details={"test_index": index},
                session=session
            )
    if result_data.interpretation == "critical":
        try:
            await create_notification(
                hospital_id=hospital_id,
                recipient_id=order["doctor_id"],
                notification_type="critical_lab_result",
                title="Critical Lab Result",
                message=(
                    f"Critical result for {tests[index]['test_name']}: "
                    f"{result_data.result}"
                ),
                data={
                    "lab_order_id": str(order_id),
                    "patient_id": str(order["patient_id"]),
                    "encounter_id": str(order["encounter_id"]),
                    "test_name": tests[index]["test_name"],
                    "result": result_data.result,
                    "unit": result_data.unit,
                    "reference_range": result_data.reference_range
                },
                send_email=True,
                dedupe_key=f"lab-order:{order_id}:critical:{index}:{order['doctor_id']}"
            )
        except Exception:
            logger.exception("Failed to create critical lab result notification")
        
    updated_order = await lab_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_lab_order(updated_order)


@router.patch("/{order_id}/approve")
async def approve_lab_report(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "lab_technician":
        raise HTTPException(status_code=403, detail="Only authorized lab technicians can approve reports")

    if not has_permission(current_user["role"], "lab_reports:approve"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await lab_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "status": "completed"
                },
                {
                    "$set": {
                        "status": "approved",
                        "approved_by": current_user["_id"],
                        "approved_at": now,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Only completed lab orders can be approved"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="lab_report_approved",
                resource_type="lab_order",
                resource_id=order_id,
                session=session
            )

    order = await lab_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    await notify_lab_report_approved(order)

    return serialize_lab_order(order)

@router.patch("/{order_id}/cancel")
async def cancel_lab_order(
    order_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can cancel lab orders")

    if not has_permission(current_user["role"], "lab_orders:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    order_id = validate_object_id(order_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await lab_orders_collection.update_one(
                {
                    "_id": order_id,
                    "hospital_id": hospital_id,
                    "doctor_id": current_user["_id"],
                    "status": "pending"
                },
                {
                    "$set": {
                        "status": "cancelled",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Only pending lab orders can be cancelled"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="lab_order_cancelled",
                resource_type="lab_order",
                resource_id=order_id,
                session=session
            )

    order = await lab_orders_collection.find_one({
        "_id": order_id,
        "hospital_id": hospital_id
    })

    return serialize_lab_order(order)