from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.core.database import notifications_collection
from app.models.notification import NotificationCreate


async def create_notification(
    notification: NotificationCreate
) -> str | None:
    notification_data = notification.model_dump()

    notification_data.update({
        "is_read": False,
        "read_at": None,
        "created_at": datetime.now(timezone.utc)
    })

    try:
        result = await notifications_collection.insert_one(
            notification_data
        )

        return str(result.inserted_id)

    except DuplicateKeyError:
        if not notification.dedupe_key:
            raise

        existing = await notifications_collection.find_one({
            "hospital_id": notification.hospital_id,
            "recipient_id": notification.recipient_id,
            "dedupe_key": notification.dedupe_key
        })

        return str(existing["_id"]) if existing else None
