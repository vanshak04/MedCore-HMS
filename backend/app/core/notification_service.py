
import logging
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.core.database import (
    notifications_collection,
    users_collection
)
from app.core.email import send_notification_email


logger = logging.getLogger(__name__)


async def create_notification(
    hospital_id,
    recipient_id,
    notification_type: str,
    title: str,
    message: str,
    data: dict | None = None,
    send_email: bool = True,
    dedupe_key: str | None = None
):
    now = datetime.now(timezone.utc)
    notification_data = data or {}

    notification = {
        "hospital_id": hospital_id,
        "recipient_id": recipient_id,
        "type": notification_type,
        "title": title,
        "message": message,
        "data": notification_data,
        "is_read": False,
        "read_at": None,
        "created_at": now
    }

    if dedupe_key:
        try:
            result = await notifications_collection.update_one(
                {
                    "hospital_id": hospital_id,
                    "recipient_id": recipient_id,
                    "dedupe_key": dedupe_key
                },
                {
                    "$setOnInsert": {
                        **notification,
                        "dedupe_key": dedupe_key
                    }
                },
                upsert=True
            )
        except DuplicateKeyError:
            existing = await notifications_collection.find_one(
                {
                    "hospital_id": hospital_id,
                    "recipient_id": recipient_id,
                    "dedupe_key": dedupe_key
                },
                {"_id": 1}
            )

            if existing:
                logger.info(
                    "Duplicate notification prevented for recipient %s with key %s",
                    recipient_id,
                    dedupe_key
                )
                return None

            raise

        if result.upserted_id is None:
            return None

        notification_id = result.upserted_id
    else:
        result = await notifications_collection.insert_one(notification)
        notification_id = result.inserted_id

    if send_email:
        try:
            user = await users_collection.find_one(
                {
                    "_id": recipient_id,
                    "hospital_id": hospital_id
                },
                {
                    "email": 1
                }
            )

            if user and user.get("email"):
                await send_notification_email(
                    email=user["email"],
                    subject=title,
                    title=title,
                    message=message
                )

        except Exception:
            logger.exception(
                "Failed to send notification email to user %s",
                recipient_id
            )

    return {
        "id": str(notification_id),
        "type": notification_type,
        "title": title,
        "message": message,
        "data": notification_data,
        "is_read": False,
        "read_at": None,
        "created_at": now
    }
