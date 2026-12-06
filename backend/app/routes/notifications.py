from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import notifications_collection
from app.core.security import get_current_user


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"]
)


def serialize_value(value):
    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, list):
        return [serialize_value(item) for item in value]

    if isinstance(value, dict):
        return {
            key: serialize_value(item)
            for key, item in value.items()
        }

    return value


def serialize_notification(notification):
    return {
        "id": str(notification["_id"]),
        "type": notification.get("type", "system"),
        "title": notification.get("title", ""),
        "message": notification.get("message", ""),
        "data": serialize_value(notification.get("data", {})),
        "is_read": notification.get("is_read", False),
        "read_at": serialize_value(notification.get("read_at")),
        "created_at": serialize_value(notification.get("created_at"))
    }


def get_notification_scope(current_user):
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not associated with a hospital"
        )

    return {
        "recipient_id": current_user["_id"],
        "hospital_id": hospital_id
    }


@router.get("/me")
async def get_my_notifications(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    query = get_notification_scope(current_user)

    total = await notifications_collection.count_documents(query)

    notifications = await notifications_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        (page - 1) * limit
    ).limit(
        limit
    ).to_list(length=limit)

    return {
        "notifications": [
            serialize_notification(notification)
            for notification in notifications
        ],
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": (total + limit - 1) // limit
        }
    }


@router.patch("/{notification_id}/read")
async def mark_notification_as_read(
    notification_id: str,
    current_user: dict = Depends(get_current_user)
):
    if not ObjectId.is_valid(notification_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid notification ID"
        )

    result = await notifications_collection.update_one(
        {
            "_id": ObjectId(notification_id),
            **get_notification_scope(current_user),
            "is_read": {"$ne": True}
        },
        {
            "$set": {
                "is_read": True,
                "read_at": datetime.now(timezone.utc)
            }
        }
    )

    if result.matched_count == 0:
        existing = await notifications_collection.find_one(
            {
                "_id": ObjectId(notification_id),
                **get_notification_scope(current_user)
            },
            {"_id": 1}
        )

        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found"
            )

    return {
        "message": "Notification marked as read"
    }


@router.patch("/read-all")
async def mark_all_notifications_as_read(
    current_user: dict = Depends(get_current_user)
):
    result = await notifications_collection.update_many(
        {
            **get_notification_scope(current_user),
            "is_read": {"$ne": True}
        },
        {
            "$set": {
                "is_read": True,
                "read_at": datetime.now(timezone.utc)
            }
        }
    )

    return {
        "message": "All notifications marked as read",
        "updated_count": result.modified_count
    }


@router.get("/unread-count")
async def get_unread_notification_count(
    current_user: dict = Depends(get_current_user)
):
    count = await notifications_collection.count_documents({
        **get_notification_scope(current_user),
        "is_read": {"$ne": True}
    })

    return {
        "unread_count": count
    }
