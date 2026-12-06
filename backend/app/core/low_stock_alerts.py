from datetime import date

from app.core.database import (
    medicines_collection,
    medicine_batches_collection,
    users_collection
)
from app.core.notification_service import create_notification


async def check_low_stock_and_notify(
    medicine_id,
    hospital_id
):
    medicine = await medicines_collection.find_one(
        {
            "_id": medicine_id,
            "hospital_id": hospital_id
        }
    )

    if not medicine:
        return

    pipeline = [
        {
            "$match": {
                "medicine_id": medicine_id,
                "hospital_id": hospital_id,
                "quantity": {"$gt": 0},
                "expiry_date": {"$gt": date.today()},
                "status": {"$ne": "quarantined"}
            }
        },
        {
            "$group": {
                "_id": None,
                "total_quantity": {"$sum": "$quantity"}
            }
        }
    ]

    result = await medicine_batches_collection.aggregate(
        pipeline
    ).to_list(length=1)

    available_quantity = (
        result[0]["total_quantity"] if result else 0
    )

    reorder_level = medicine["reorder_level"]

    # Reset alert state when stock recovers.
    if available_quantity > reorder_level:
        await medicines_collection.update_one(
            {
                "_id": medicine_id,
                "hospital_id": hospital_id
            },
            {
                "$set": {
                    "low_stock_alert_active": False
                }
            }
        )
        return

    # Only generate an alert when entering the low-stock state.
    state_update = await medicines_collection.update_one(
        {
            "_id": medicine_id,
            "hospital_id": hospital_id,
            "low_stock_alert_active": {"$ne": True}
        },
        {
            "$set": {
                "low_stock_alert_active": True
            }
        }
    )

    if state_update.modified_count != 1:
        return

    staff_cursor = users_collection.find(
        {
            "hospital_id": hospital_id,
            "role": {
                "$in": ["pharmacist", "hospital_admin"]
            }
        }
    )

    staff = await staff_cursor.to_list(length=None)

    message = (
        f'{medicine["medicine_name"]} has '
        f'{available_quantity} units remaining. '
        f'Reorder level: {reorder_level}.'
    )

    for user in staff:
        await create_notification(
            hospital_id=hospital_id,
            recipient_id=user["_id"],
            notification_type="low_stock",
            title="Low medicine stock",
            message=message,
            data={
                "medicine_id": str(medicine_id),
                "available_quantity": available_quantity,
                "reorder_level": reorder_level
            }
        )
