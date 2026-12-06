from app.models.user import UserResponse
from datetime import datetime, timezone
from bson import ObjectId
user_response = UserResponse(
    id=ObjectId(),
    full_name="John Smith",
    email="john@example.com",
    account_status="active",
    created_at=datetime.now(timezone.utc),
    updated_at=datetime.now(timezone.utc)
)


print(type(user_response.id))

print(user_response.model_dump(mode="json"))