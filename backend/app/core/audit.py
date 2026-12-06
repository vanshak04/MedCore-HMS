from datetime import datetime, timezone

from fastapi import Request

from app.core.database import audit_logs_collection


async def create_audit_log(
    user_id: str | None,
    action: str,
    resource: str | None = None,
    resource_id: str | None = None,
    request: Request | None = None,
    details: dict | None = None,
    session=None,
    resource_type: str | None = None
):
    resolved_resource = resource or resource_type

    if not resolved_resource:
        raise ValueError("Audit resource is required")

    log_entry = {
        "user_id": str(user_id) if user_id is not None else None,
        "action": action,
        "resource": resolved_resource,
        "resource_id": str(resource_id) if resource_id is not None else None,
        "ip_address": (
            request.client.host
            if request and request.client
            else None
        ),
        "method": request.method if request else None,
        "endpoint": request.url.path if request else None,
        "timestamp": datetime.now(timezone.utc),
        "details": details or {}
    }

    await audit_logs_collection.insert_one(
        log_entry,
        session=session
    )
