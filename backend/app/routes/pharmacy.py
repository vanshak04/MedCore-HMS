
from datetime import datetime, date, timedelta, timezone, time
import logging
import re

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.errors import DuplicateKeyError

from app.core.database import (
    client,
    medicines_collection,
    medicine_batches_collection,
    medicine_expiry_reports_collection
)
from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.medicine import MedicineCreate, MedicineBatchCreate
from app.core.audit import create_audit_log
from app.core.low_stock_alerts import check_low_stock_and_notify


router = APIRouter(prefix="/pharmacy", tags=["Pharmacy"])
logger = logging.getLogger(__name__)


def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid ID")
    return ObjectId(value)


def date_to_utc_datetime(value: date) -> datetime:
    return datetime.combine(
        value,
        time.min,
        tzinfo=timezone.utc
    )


@router.post("/medicines", status_code=status.HTTP_201_CREATED)
async def create_medicine(
    medicine_data: MedicineCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(
            status_code=403,
            detail="Only pharmacists can manage medicines"
        )

    if not has_permission(current_user["role"], "inventory:manage"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    existing = await medicines_collection.find_one({
        "hospital_id": hospital_id,
        "medicine_name": medicine_data.medicine_name
    })

    if existing:
        raise HTTPException(status_code=409, detail="Medicine already exists")

    now = datetime.now(timezone.utc)

    medicine = {
        "hospital_id": hospital_id,
        **medicine_data.model_dump(),
        "created_at": now,
        "updated_at": now
    }

    try:
        async with client.start_session() as session:
            async with session.start_transaction():
                result = await medicines_collection.insert_one(
                    medicine,
                    session=session
                )

                await create_audit_log(
                    user_id=current_user["_id"],
                    action="medicine_created",
                    resource_type="medicine",
                    resource_id=result.inserted_id,
                    session=session
                )
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Medicine already exists"
        )

    return {
        "id": str(result.inserted_id),
        **medicine_data.model_dump(),
        "hospital_id": str(hospital_id),
        "created_at": now
    }


@router.get("/medicines")
async def get_medicines(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    medicines = await medicines_collection.find({
        "hospital_id": hospital_id
    }).to_list(length=100)

    return [
        {
            "id": str(medicine["_id"]),
            "medicine_name": medicine["medicine_name"],
            "generic_name": medicine["generic_name"],
            "form": medicine["form"],
            "reorder_level": medicine["reorder_level"]
        }
        for medicine in medicines
    ]


@router.post("/batches", status_code=status.HTTP_201_CREATED)
async def create_medicine_batch(
    batch_data: MedicineBatchCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(status_code=403, detail="Permission denied")

    if not has_permission(current_user["role"], "inventory:manage"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    medicine = await medicines_collection.find_one({
        "_id": batch_data.medicine_id,
        "hospital_id": hospital_id
    })

    if not medicine:
        raise HTTPException(status_code=404, detail="Medicine not found")

    if batch_data.manufacturing_date > date.today():
        raise HTTPException(status_code=400, detail="Invalid manufacturing date")

    if batch_data.expiry_date <= date.today():
        raise HTTPException(status_code=400, detail="Cannot add expired medicine")

    if batch_data.expiry_date <= batch_data.manufacturing_date:
        raise HTTPException(
            status_code=400,
            detail="Expiry must follow manufacturing date"
        )

    existing_batch = await medicine_batches_collection.find_one({
        "hospital_id": hospital_id,
        "medicine_id": batch_data.medicine_id,
        "batch_number": batch_data.batch_number
    })

    if existing_batch:
        raise HTTPException(status_code=409, detail="Batch already exists")

    now = datetime.now(timezone.utc)

    batch = {
        "hospital_id": hospital_id,
        **batch_data.model_dump(exclude={"manufacturing_date", "expiry_date"}),
        "manufacturing_date": date_to_utc_datetime(
            batch_data.manufacturing_date
        ),
        "expiry_date": date_to_utc_datetime(batch_data.expiry_date),
        "status": "active",
        "created_at": now,
        "updated_at": now
    }

    try:
        async with client.start_session() as session:
            async with session.start_transaction():
                result = await medicine_batches_collection.insert_one(
                    batch,
                    session=session
                )

                await create_audit_log(
                    user_id=current_user["_id"],
                    action="medicine_batch_created",
                    resource_type="medicine_batch",
                    resource_id=result.inserted_id,
                    session=session
                )
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Batch already exists"
        )

    try:
        await check_low_stock_and_notify(
            medicine_id=batch_data.medicine_id,
            hospital_id=hospital_id
        )
    except Exception:
        logger.exception(
            "Low-stock notification failed after batch creation"
        )

    return {
        "id": str(result.inserted_id),
        "medicine_id": str(batch_data.medicine_id),
        "batch_number": batch_data.batch_number,
        "quantity": batch_data.quantity,
        "expiry_date": batch_data.expiry_date,
        "created_at": now
    }


@router.get("/batches")
async def get_medicine_batches(
    medicine_id: str | None = None,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    query = {"hospital_id": hospital_id}

    if medicine_id:
        query["medicine_id"] = validate_object_id(medicine_id)

    cursor = medicine_batches_collection.find(query).sort(
        "expiry_date", 1
    )

    batches = await cursor.to_list(length=500)

    return [
        {
            "id": str(batch["_id"]),
            "medicine_id": str(batch["medicine_id"]),
            "batch_number": batch["batch_number"],
            "manufacturing_date": batch["manufacturing_date"],
            "expiry_date": batch["expiry_date"],
            "quantity": batch["quantity"],
            "unit_cost": batch["unit_cost"],
            "mrp": batch["mrp"],
            "status": batch.get("status", "active")
        }
        for batch in batches
    ]


@router.get("/low-stock")
async def get_low_stock(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    medicines = await medicines_collection.find({
        "hospital_id": hospital_id
    }).to_list(length=500)

    low_stock = []

    for medicine in medicines:
        pipeline = [
            {
                "$match": {
                    "hospital_id": hospital_id,
                    "medicine_id": medicine["_id"],
                    "quantity": {"$gt": 0},
                    "expiry_date": {
                        "$gte": date_to_utc_datetime(
                            date.today() + timedelta(days=1)
                        )
                    },
                    "status": "active"
                }
            },
            {
                "$group": {
                    "_id": None,
                    "total_quantity": {"$sum": "$quantity"}
                }
            }
        ]

        cursor = await medicine_batches_collection.aggregate(pipeline)
        result = await cursor.to_list(length=1)

        total_quantity = result[0]["total_quantity"] if result else 0

        if total_quantity <= medicine["reorder_level"]:
            low_stock.append({
                "medicine_id": str(medicine["_id"]),
                "medicine_name": medicine["medicine_name"],
                "available_quantity": total_quantity,
                "reorder_level": medicine["reorder_level"]
            })

    return low_stock


@router.get("/expired-batches")
async def get_expired_batches(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(
            status_code=403,
            detail="Only pharmacists can access expired batches"
        )

    if not has_permission(current_user["role"], "inventory:manage"):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    batches = await medicine_batches_collection.find({
        "hospital_id": hospital_id,
        "status": "quarantined"
    }).sort("expiry_date", 1).to_list(length=500)

    return [
        {
            "id": str(batch["_id"]),
            "medicine_id": str(batch["medicine_id"]),
            "batch_number": batch["batch_number"],
            "expiry_date": batch["expiry_date"],
            "quantity": batch["quantity"],
            "status": batch.get("status", "quarantined")
        }
        for batch in batches
    ]


@router.patch("/expired-batches/quarantine")
async def quarantine_expired_batches(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(
            status_code=403,
            detail="Only pharmacists can quarantine expired batches"
        )

    if not has_permission(current_user["role"], "inventory:manage"):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    tomorrow_utc = date_to_utc_datetime(
        date.today() + timedelta(days=1)
    )
    now = datetime.now(timezone.utc)

    result = await medicine_batches_collection.update_many(
        {
            "hospital_id": hospital_id,
            "expiry_date": {"$lt": tomorrow_utc},
            "status": {"$ne": "quarantined"}
        },
        {
            "$set": {
                "status": "quarantined",
                "updated_at": now
            }
        }
    )

    return {
        "message": "Expired batches quarantined successfully",
        "quarantined_count": result.modified_count
    }


@router.get("/medicines/search")
async def search_medicines(
    q: str = Query(..., min_length=2, max_length=100),
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]

    if role == "doctor":
        if not has_permission(role, "prescriptions:create"):
            raise HTTPException(status_code=403, detail="Permission denied")
    elif role == "pharmacist":
        if not has_permission(role, "inventory:manage"):
            raise HTTPException(status_code=403, detail="Permission denied")
    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    search_pattern = re.escape(q.strip())

    medicines = await medicines_collection.find({
        "hospital_id": hospital_id,
        "$or": [
            {"medicine_name": {"$regex": search_pattern, "$options": "i"}},
            {"generic_name": {"$regex": search_pattern, "$options": "i"}}
        ]
    }).limit(20).to_list(length=20)

    results = []

    for medicine in medicines:
        stock_pipeline = [
            {
                "$match": {
                    "hospital_id": hospital_id,
                    "medicine_id": medicine["_id"],
                    "expiry_date": {
                        "$gte": date_to_utc_datetime(
                            date.today() + timedelta(days=1)
                        )
                    },
                    "quantity": {"$gt": 0},
                    "status": "active"
                }
            },
            {
                "$group": {
                    "_id": None,
                    "available_quantity": {"$sum": "$quantity"}
                }
            }
        ]

        stock_cursor = await medicine_batches_collection.aggregate(
            stock_pipeline
        )
        stock_result = await stock_cursor.to_list(length=1)

        available_quantity = (
            stock_result[0]["available_quantity"]
            if stock_result else 0
        )

        results.append({
            "medicine_id": str(medicine["_id"]),
            "medicine_name": medicine["medicine_name"],
            "generic_name": medicine["generic_name"],
            "form": medicine["form"],
            "available_quantity": available_quantity
        })

    return results


@router.get("/expiry-report")
async def get_medicine_expiry_report(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(
            status_code=403,
            detail="Only pharmacists can access expiry reports"
        )

    if not has_permission(
        current_user["role"],
        "inventory:manage"
    ):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    report = await medicine_expiry_reports_collection.find_one(
        {"hospital_id": hospital_id},
        sort=[("report_date", -1)]
    )

    if not report:
        raise HTTPException(
            status_code=404,
            detail="No expiry report available yet"
        )

    report["id"] = str(report.pop("_id"))
    report["hospital_id"] = str(report["hospital_id"])

    for batch in report["batches"]:
        batch["batch_id"] = str(batch["batch_id"])
        batch["medicine_id"] = str(batch["medicine_id"])

    return report
