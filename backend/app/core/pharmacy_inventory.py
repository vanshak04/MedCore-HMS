from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException

from app.core.database import medicine_batches_collection


def date_to_utc_datetime(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def get_non_expired_cutoff() -> datetime:
    return date_to_utc_datetime(date.today() + timedelta(days=1))


async def deduct_stock_fifo(
    medicine_id,
    hospital_id,
    required_quantity,
    session
):
    if (
        isinstance(required_quantity, bool)
        or not isinstance(required_quantity, int)
        or required_quantity <= 0
    ):
        raise HTTPException(
            status_code=400,
            detail="Required quantity must be a positive integer"
        )

    now = datetime.now(timezone.utc)
    cutoff = get_non_expired_cutoff()

    query = {
        "medicine_id": medicine_id,
        "hospital_id": hospital_id,
        "quantity": {"$gt": 0},
        "expiry_date": {"$gte": cutoff},
        "status": "active"
    }

    batches = await medicine_batches_collection.find(
        query,
        session=session
    ).sort([
        ("created_at", 1),
        ("_id", 1)
    ]).to_list(length=None)

    available_quantity = sum(
        batch["quantity"] for batch in batches
    )

    if available_quantity < required_quantity:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock. Available: {available_quantity}"
        )

    remaining = required_quantity
    allocations = []

    for batch in batches:
        if remaining <= 0:
            break

        deduction = min(batch["quantity"], remaining)

        result = await medicine_batches_collection.update_one(
            {
                "_id": batch["_id"],
                "hospital_id": hospital_id,
                "medicine_id": medicine_id,
                "quantity": {"$gte": deduction},
                "expiry_date": {"$gte": cutoff},
                "status": "active"
            },
            {
                "$inc": {"quantity": -deduction},
                "$set": {"updated_at": now}
            },
            session=session
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=409,
                detail="Inventory changed. Please retry"
            )

        allocations.append({
            "batch_id": batch["_id"],
            "batch_number": batch["batch_number"],
            "quantity": deduction
        })

        remaining -= deduction

    if remaining > 0:
        raise HTTPException(
            status_code=409,
            detail="Unable to allocate the requested stock"
        )

    return allocations