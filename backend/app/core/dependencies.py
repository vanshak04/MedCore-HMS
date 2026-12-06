from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from bson import ObjectId


from app.core.database import users_collection, hospitals_collection
from app.core.security import verify_access_token
from app.core.permissions import has_permission

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials
    payload = verify_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token payload"
        )

    if not isinstance(user_id, str) or not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token payload"
        )

    matching_user = await users_collection.find_one(
        {"_id": ObjectId(user_id)}
    )

    if matching_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    if matching_user.get("account_status") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active"
        )

    return matching_user


def require_permission(permission: str):
    async def permission_checker(
        current_user: dict = Depends(get_current_user)
    ):
        user_role = current_user.get("role", "patient")

        if not has_permission(user_role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action"
            )

        return current_user

    return permission_checker

def require_hospital_access():
    async def hospital_access_checker(
        hospital_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        if not ObjectId.is_valid(hospital_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid hospital ID"
            )

        hospital_object_id = ObjectId(hospital_id)

        hospital = await hospitals_collection.find_one({
            "_id": hospital_object_id,
            "status": "active"
        })

        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital not found or inactive"
            )

        user_role = current_user.get("role")

        if user_role != "super_admin":
            user_hospital_id = current_user.get("hospital_id")

            if not ObjectId.is_valid(user_hospital_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not assigned to this hospital"
                )

            if ObjectId(user_hospital_id) != hospital_object_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You cannot access another hospital's data"
                )

        return current_user

    return hospital_access_checker
