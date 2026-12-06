import asyncio
import logging
from datetime import datetime, time, timedelta, timezone

from app.core.database import (
    hospitals_collection,
    medicines_collection,
    medicine_batches_collection,
    medicine_expiry_reports_collection,
    users_collection
)

from app.core.notification_service import create_notification

logger = logging.getLogger(__name__)

async def generate_medicine_expiry_reports():
    today = datetime.now(timezone.utc).date()
    end_date = today + timedelta(days=30)
    generated_at = datetime.now(timezone.utc)

    hospitals = await hospitals_collection.find(
        {},
        {"_id": 1}
    ).to_list(length=None)

    for hospital in hospitals:
        hospital_id = hospital["_id"]

        batches = await medicine_batches_collection.find({
            "hospital_id": hospital_id,
            "quantity": {"$gt": 0},
            "expiry_date": {
                "$gte": today,
                "$lte": end_date
            },
            "status": "active"
        }).sort(
            "expiry_date", 1
        ).to_list(length=None)

        medicine_ids = list({
            batch["medicine_id"] for batch in batches
        })

        medicines = await medicines_collection.find({
            "_id": {"$in": medicine_ids},
            "hospital_id": hospital_id
        }).to_list(length=None) if medicine_ids else []

        medicine_names = {
            medicine["_id"]: medicine["medicine_name"]
            for medicine in medicines
        }

        report_batches = [
            {
                "batch_id": batch["_id"],
                "medicine_id": batch["medicine_id"],
                "medicine_name": medicine_names.get(
                    batch["medicine_id"],
                    "Unknown medicine"
                ),
                "batch_number": batch["batch_number"],
                "expiry_date": batch["expiry_date"],
                "remaining_quantity": batch["quantity"]
            }
            for batch in batches
        ]

        report = {
            "hospital_id": hospital_id,
            "report_date": today,
            "generated_at": generated_at,
            "period_start": today,
            "period_end": end_date,
            "total_batches": len(report_batches),
            "batches": report_batches
        }

        await medicine_expiry_reports_collection.update_one(
            {
                "hospital_id": hospital_id,
                "report_date": today
            },
            {
                "$set": report
            },
            upsert=True
        )

        if not report_batches:
            continue

        staff = await users_collection.find({
            "hospital_id": hospital_id,
            "role": {
                "$in": ["pharmacist", "hospital_admin"]
            }
        }).to_list(length=None)

        expiring_medicines = sorted({
            batch["medicine_name"]
            for batch in report_batches
        })

        message = (
            f'{len(report_batches)} medicine batches are expiring '
            f'within 30 days. Medicines: '
            f'{", ".join(expiring_medicines[:10])}. '
            f'Please review the expiry report.'
        )

        for user in staff:
            await create_notification(
                hospital_id=hospital_id,
                recipient_id=user["_id"],
                notification_type="medicine_expiry",
                title="Medicine Expiry Alert",
                message=message,
                data={
                    "report_date": today.isoformat(),
                    "total_batches": len(report_batches),
                    "period_end": end_date.isoformat()
                },
                dedupe_key=f"medicine_expiry:{today.isoformat()}"
            )


async def run_expiry_report_scheduler():
    while True:
        now = datetime.now(timezone.utc)

        tomorrow = now.date() + timedelta(days=1)

        next_run = datetime.combine(
            tomorrow,
            time.min,
            tzinfo=timezone.utc
        )

        seconds_until_run = (
            next_run - now
        ).total_seconds()

        await asyncio.sleep(seconds_until_run)

        try:
            await generate_medicine_expiry_reports()
            logger.info("Medicine expiry reports generated successfully.")

        except asyncio.CancelledError:
            raise

        except Exception as error:
            logger.exception("Medicine expiry report failed")
