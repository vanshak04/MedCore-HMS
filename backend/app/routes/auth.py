from fastapi import APIRouter, HTTPException,status,Response,Cookie,Depends,Header,Request

from app.models.user import UserCreate, UserInDB,UserResponse, UserLogin,EmailVerificationRequest,EmailVerificationResendRequest,ForgotPasswordRequest,ResetPasswordRequest

from app.core.database import users_collection,refresh_tokens_collection,client,hospitals_collection,patients_collection

from app.models.patient import PatientSelfRegistration, PatientInDB

from app.core.security import hash_password,verify_password,create_access_token, create_email_verification_token,verify_email_token,create_refresh_token,verify_refresh_token,create_password_reset_token,verify_password_reset_token

from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.core.email import send_verification_email,send_password_reset_email

from bson import ObjectId

import secrets

from app.core.audit import create_audit_log

from app.core.dependencies import get_current_user

from app.core.permissions import get_role_permissions

router=APIRouter(prefix="/auth")



def validate_csrf_token(
    csrf_cookie: str | None,
    csrf_header: str | None
):
    if not csrf_cookie or not csrf_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing"
        )

    if not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token"
        )
        
@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    current_user["permissions"] = get_role_permissions(current_user["role"])
    return current_user


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
async def register_user(user_data: UserCreate, request: Request):
    normalized_email = user_data.email.lower().strip()

    existing_user = await users_collection.find_one(
        {"email": normalized_email}
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    hashed_password = hash_password(user_data.password)

    new_user = UserInDB(
        full_name=user_data.full_name,
        email=normalized_email,
        phone_number=user_data.phone_number,
        password_hash=hashed_password,
        account_status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    user_document = new_user.model_dump(
        by_alias=True,
        exclude_none=True
    )

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                result = await users_collection.insert_one(
                    user_document,
                    session=session
                )

                user_id = result.inserted_id

                await create_audit_log(
                    user_id=str(user_id),
                    action="CREATE",
                    resource="user",
                    resource_id=str(user_id),
                    request=request,
                    details={"event": "user_registration"},
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    otp = await create_email_verification_token(user_id)

    await send_verification_email(normalized_email, otp)

    user_response = UserResponse(
        id=user_id,
        full_name=new_user.full_name,
        email=new_user.email,
        account_status=new_user.account_status,
        created_at=new_user.created_at,
        updated_at=new_user.updated_at,
        email_verified_at=new_user.email_verified_at,
        status_details=new_user.status_details
    )

    return user_response

@router.post("/patient/register", status_code=status.HTTP_201_CREATED)
async def register_patient(
    patient_data: PatientSelfRegistration,
    request: Request
):
    now = datetime.now(timezone.utc)

    normalized_email = patient_data.email.lower().strip()

    hospital_id = ObjectId(str(patient_data.hospital_id))

    hospital = await hospitals_collection.find_one({
        "_id": hospital_id,
        "status": "active"
    })

    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected hospital is unavailable"
        )

    existing_user = await users_collection.find_one({
        "email": normalized_email
    })

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    user_id = ObjectId()
    patient_id = ObjectId()

    new_user = UserInDB(
        _id=user_id,
        full_name=patient_data.full_name,
        email=normalized_email,
        phone_number=patient_data.phone_number,
        password_hash=hash_password(patient_data.password),
        role="patient",
        hospital_id=hospital_id,
        account_status="active",
        created_at=now,
        updated_at=now
    )

    user_document = new_user.model_dump(
        by_alias=True,
        exclude_none=True
    )

    patient_number = f"PAT-{now.strftime('%Y%m%d%H%M%S%f')}"

    patient_fields = patient_data.model_dump(
        exclude={
            "hospital_id",
            "password",
            "email"
        }
    )

    new_patient = PatientInDB(
        _id=patient_id,
        hospital_id=str(hospital_id),
        user_id=str(user_id),
        patient_number=patient_number,
        email=normalized_email,
        created_at=now,
        updated_at=now,
        **patient_fields
    )

    patient_document = new_patient.model_dump(
        by_alias=True,
        exclude_none=True
    )

    if patient_document.get("date_of_birth"):
        patient_document["date_of_birth"] = (
            patient_document["date_of_birth"].isoformat()
            if hasattr(patient_document["date_of_birth"], "isoformat")
            else patient_document["date_of_birth"]
        )

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                await users_collection.insert_one(
                    user_document,
                    session=session
                )

                await patients_collection.insert_one(
                    patient_document,
                    session=session
                )

                await create_audit_log(
                    user_id=str(user_id),
                    action="PATIENT_SELF_REGISTRATION",
                    resource="patient",
                    resource_id=str(patient_id),
                    request=request,
                    details={
                        "hospital_id": str(hospital_id),
                        "patient_number": patient_number
                    },
                    session=session
                )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or patient record already exists"
        )

    email_sent = False

    try:
        otp = await create_email_verification_token(user_id)
        await send_verification_email(normalized_email, otp)
        email_sent = True
    except Exception:
        email_sent = False

    return {
        "message": (
            "Patient registered successfully. Please verify your email."
            if email_sent
            else "Patient account was created, but the verification email could not be sent. Please request a new verification email."
        ),
        "user_id": str(user_id),
        "patient_id": str(patient_id),
        "patient_number": patient_number,
        "hospital_id": str(hospital_id),
        "email_verification_required": True,
        "email_sent": email_sent
    }
    
@router.post("/verify-email")
async def verify_email(
    verification_request: EmailVerificationRequest,
    request: Request
):
    normalized_email = verification_request.email.lower().strip()

    matching_email = await users_collection.find_one(
        {"email": normalized_email}
    )

    if matching_email is None:
        raise HTTPException(
            status_code=400,
            detail="User does not exist"
        )

    if matching_email.get("email_verified_at") is not None:
        raise HTTPException(
            status_code=400,
            detail="Email is already verified"
        )

    user_id = None
    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async with await session.start_transaction():
            user_id = await verify_email_token(
                matching_email["_id"],
                verification_request.token,
                session=session
            )

            if user_id is not None:
                result = await users_collection.update_one(
                    {
                        "_id": user_id,
                        "email_verified_at": None
                    },
                    {
                        "$set": {
                            "email_verified_at": now
                        }
                    },
                    session=session
                )

                if result.modified_count == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="Email verification could not be completed"
                    )

                await create_audit_log(
                    user_id=str(user_id),
                    action="VERIFY_EMAIL",
                    resource="user",
                    resource_id=str(user_id),
                    request=request,
                    session=session
                )

    if user_id is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired verification token"
        )

    return {
        "message": "Email verified successfully"
    }

       

@router.post("/resend-verification")
async def resend_email_verification(request: EmailVerificationResendRequest):
    normalized_email = request.email.lower().strip()

    matching_user = await users_collection.find_one(
        {"email": normalized_email}
    )

    if matching_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found."
        )

    if matching_user.get("email_verified_at") is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already verified."
        )

    try:
        otp = await create_email_verification_token(matching_user["_id"])
        await send_verification_email(matching_user["email"], otp)

    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification email could not be sent. Please try again later."
        )

    return {
        "message": "A new verification code has been sent."
    }

    
@router.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest):

    normalized_email = request.email.lower().strip()

    matching_user = await users_collection.find_one(
        {"email": normalized_email}
    )

    if matching_user is not None:
        user_id = str(matching_user["_id"])

        token = await create_password_reset_token(user_id)

        await send_password_reset_email(
            normalized_email,
            token
        )

    return {
        "message": "If an account exists with this email, a password reset link has been sent."
    }


@router.post("/reset-password")
async def reset_password(reset_request: ResetPasswordRequest, request: Request):
    user_id = await verify_password_reset_token(reset_request.token)

    if user_id is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired password reset token."
        )

    new_password_hash = hash_password(reset_request.new_password)
    now = datetime.now(timezone.utc)
    user_object_id = ObjectId(user_id)

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                result = await users_collection.update_one(
                    {"_id": user_object_id},
                    {
                        "$set": {
                            "password_hash": new_password_hash,
                            "updated_at": now
                        }
                    },
                    session=session
                )

                if result.matched_count == 0:
                    raise HTTPException(
                        status_code=404,
                        detail="User not found."
                    )

                await refresh_tokens_collection.update_many(
                    {
                        "user_id": user_object_id,
                        "revoked_at": None
                    },
                    {
                        "$set": {
                            "revoked_at": now
                        }
                    },
                    session=session
                )

                await create_audit_log(
                    user_id=str(user_id),
                    action="RESET_PASSWORD",
                    resource="user",
                    resource_id=str(user_id),
                    request=request,
                    session=session
                )

    except HTTPException:
        raise

    return {
        "message": "Password reset successfully. Please log in again."
    }

           
@router.post("/login")
async def login_user(user_data: UserLogin, response: Response,request: Request):
    fetch_email = user_data.email.lower().strip()

    matching_email = await users_collection.find_one(
        {"email": fetch_email}
    )

    if matching_email is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if matching_email.get("role") == "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please use the patient login page"
        )
        
    if matching_email.get("role") == "hospital_admin":
        hospital_id = matching_email.get("hospital_id")

        hospital = await hospitals_collection.find_one({
            "_id": hospital_id,
            "status": "active"
        })

        if not hospital:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your hospital registration is awaiting approval"
            )
            
    password_valid = verify_password(
        user_data.password,
        matching_email["password_hash"]
    )

    if password_valid is False:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if matching_email["account_status"] != "active":
        raise HTTPException(
            status_code=403,
            detail="Account is not active"
        )

    if matching_email.get("email_verified_at") is None:
        raise HTTPException(
            status_code=403,
            detail="Email address is not verified"
        )

    jwt_payload = {"sub": str(matching_email["_id"])}
    access_token = create_access_token(jwt_payload)

    refresh_token = await create_refresh_token(
        matching_email["_id"]
    )

    csrf_token = secrets.token_urlsafe(32)

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/auth"
    )

    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/"
    )
    
    await create_audit_log(
        user_id=str(matching_email["_id"]),
        action="LOGIN",
        resource="user",
        resource_id=str(matching_email["_id"]),
        request=request
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }

@router.post("/patient/login")
async def patient_login(
    user_data: UserLogin,
    response: Response,
    request: Request
):
    normalized_email = user_data.email.lower().strip()

    user = await users_collection.find_one({
        "email": normalized_email,
        "role": "patient"
    })

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not verify_password(user_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if user.get("account_status") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active"
        )

    if user.get("email_verified_at") is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified"
        )

    hospital = await hospitals_collection.find_one({
        "_id": user.get("hospital_id"),
        "status": "active"
    })

    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your hospital is currently unavailable"
        )

    access_token = create_access_token({
        "sub": str(user["_id"])
    })

    refresh_token = await create_refresh_token(user["_id"])
    csrf_token = secrets.token_urlsafe(32)

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/auth"
    )

    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/"
    )

    await create_audit_log(
        user_id=str(user["_id"]),
        action="PATIENT_LOGIN",
        resource="user",
        resource_id=str(user["_id"]),
        request=request
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
    
@router.post("/refresh")
async def refresh_access_token(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    csrf_cookie: str | None = Cookie(default=None, alias="csrf_token"),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token")
):
    validate_csrf_token(csrf_cookie, csrf_header)

    if refresh_token is None:
        raise HTTPException(
            status_code=401,
            detail="Refresh token is missing."
        )

    user_id = await verify_refresh_token(refresh_token)

    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired refresh token"
        )

    jwt_payload = {"sub": str(user_id)}
    access_token = create_access_token(jwt_payload)

    new_refresh_token = await create_refresh_token(user_id)
    new_csrf_token = secrets.token_urlsafe(32)

    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/auth"
    )

    response.set_cookie(
        key="csrf_token",
        value=new_csrf_token,
        httponly=False,
        secure=False,
        samesite="strict",
        max_age=7 * 24 * 60 * 60,
        path="/"
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
    
@router.post("/logout")
async def logout_user(
    response: Response,
    request: Request,
    refresh_token: str | None = Cookie(default=None),
    csrf_cookie: str | None = Cookie(default=None, alias="csrf_token"),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token")
):
    validate_csrf_token(csrf_cookie, csrf_header)

    if refresh_token is None:
        raise HTTPException(
            status_code=401,
            detail="Refresh token is missing."
        )

    user_id = await verify_refresh_token(refresh_token)

    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired refresh token"
        )

    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        httponly=True,
        secure=False,
        samesite="strict"
    )

    response.delete_cookie(
        key="csrf_token",
        path="/",
        httponly=False,
        secure=False,
        samesite="strict"
    )

    await create_audit_log(
        user_id=str(user_id),
        action="LOGOUT",
        resource="user",
        resource_id=str(user_id),
        request=request
    )
    
    return {
        "message": "Logged out successfully"
    }