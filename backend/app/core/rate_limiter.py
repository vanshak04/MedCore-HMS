
import hashlib
import math
import time

from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import JSONResponse

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.database import rate_limit_collection


AUTH_LIMIT = 100
AUTH_WINDOW = 15 * 60 

API_LIMIT = 1000
API_WINDOW = 60  


async def increment_counter(
    counter_id: str,
    expires_at: datetime
) -> dict:

    try:
        result = await rate_limit_collection.find_one_and_update(
            {"_id": counter_id},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {
                    "expires_at": expires_at
                }
            },
            upsert=True,
            return_document=ReturnDocument.AFTER
        )

        return result

    except DuplicateKeyError:
        result = await rate_limit_collection.find_one_and_update(
            {"_id": counter_id},
            {"$inc": {"count": 1}},
            return_document=ReturnDocument.AFTER
        )

        return result


async def rate_limit_middleware(
    request: Request,
    call_next
):

    path = request.url.path

    if request.method == "OPTIONS":
        return await call_next(request)

    if path in {"/docs", "/redoc", "/openapi.json"}:
        return await call_next(request)
    
    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    if path == "/auth" or path.startswith("/auth/"):
        scope = "auth"
        limit = AUTH_LIMIT
        window = AUTH_WINDOW
    else:
        scope = "api"
        limit = API_LIMIT
        window = API_WINDOW

    current_time = int(time.time())

    window_start = (current_time // window) * window
    reset_time = window_start + window

    ip_hash = hashlib.sha256(
        client_ip.encode("utf-8")
    ).hexdigest()

    counter_id = (
        f"{scope}:{ip_hash}:{window_start}"
    )

    expires_at = datetime.fromtimestamp(
        reset_time + 3600,
        tz=timezone.utc
    )

    try:
        counter = await increment_counter(
            counter_id,
            expires_at
        )

    except Exception:

        return JSONResponse(
            status_code=503,
            content={
                "detail": "Rate limiting service temporarily unavailable"
            }
        )

    request_count = counter["count"]

    remaining = max(0, limit - request_count)
    retry_after = max(1, reset_time - current_time)

    headers = {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Reset": str(reset_time)
    }

    if request_count > limit:
        headers["Retry-After"] = str(
            math.ceil(retry_after)
        )

        return JSONResponse(
            status_code=429,
            content={
                "detail": "Too many requests. Please try again later."
            },
            headers=headers
        )

    response = await call_next(request)

    for name, value in headers.items():
        response.headers[name] = value

    return response
