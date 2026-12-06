import asyncio
import logging
from datetime import datetime, timezone, timedelta

from app.core.database import (
    appointments_collection,
    patients_collection
)
from app.core.notification_service import create_notification


logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 60
REMINDER_WINDOW_MINUTES = 5

REMINDER_TYPES = [
    (24, "24_hour"),
    (1, "1_hour")
]


def normalize_datetime(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


async def send_appointment_reminder(appointment, hours_before):
    hospital_id = appointment["hospital_id"]

    patient = await patients_collection.find_one(
        {
            "_id": appointment["patient_id"],
            "hospital_id": hospital_id,
            "is_deleted": False
        },
        {"user_id": 1}
    )

    if not patient or not patient.get("user_id"):
        return

    scheduled_at = normalize_datetime(appointment["scheduled_at"])

    reminder_label = (
        "24 hours"
        if hours_before == 24
        else "1 hour"
    )

    title = f"Appointment Reminder - {reminder_label}"

    message = (
        f"You have an appointment scheduled in {reminder_label}. "
        f"Please arrive on time."
    )

    await create_notification(
        hospital_id=hospital_id,
        recipient_id=patient["user_id"],
        notification_type="appointment_reminder",
        title=title,
        message=message,
        data={
            "appointment_id": str(appointment["_id"]),
            "doctor_id": str(appointment["doctor_id"]),
            "scheduled_at": scheduled_at.isoformat(),
            "hours_before": hours_before
        },
        send_email=True,
        dedupe_key=(
            f"appointment:{appointment['_id']}:"
            f"reminder:{hours_before}h:{patient['user_id']}"
        )
    )


async def process_appointment_reminders():
    now = datetime.now(timezone.utc)
    window = timedelta(minutes=REMINDER_WINDOW_MINUTES)

    for hours_before, reminder_key in REMINDER_TYPES:
        target_time = now + timedelta(hours=hours_before)

        lower_bound = target_time - window

        cursor = appointments_collection.find({
            "scheduled_at": {
                "$gt": lower_bound,
                "$lte": target_time
            },
            "status": {
                "$in": ["PENDING", "CONFIRMED"]
            }
        })

        async for appointment in cursor:
            try:
                await send_appointment_reminder(
                    appointment,
                    hours_before
                )
            except Exception:
                logger.exception(
                    "Failed to send %s reminder for appointment %s",
                    reminder_key,
                    appointment.get("_id")
                )


async def run_appointment_reminder_scheduler():
    logger.info("Appointment reminder scheduler started")

    while True:
        try:
            await process_appointment_reminders()

        except asyncio.CancelledError:
            logger.info("Appointment reminder scheduler stopped")
            raise

        except Exception:
            logger.exception(
                "Appointment reminder scheduler encountered an error"
            )

        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
