from pwdlib import PasswordHash
import jwt, secrets,hashlib
from app.core.config import JWT_SECRET, OTP_HASH_SECRET
from datetime import datetime, timedelta, timezone
from jwt.exceptions import InvalidTokenError
from app.core.database import email_verification_tokens_collection, refresh_tokens_collection,password_reset_tokens_collection,phone_verification_tokens_collection,users_collection
from pymongo import ReturnDocument
import hmac
from fastapi import HTTPException,Depends,status
from fastapi.security import OAuth2PasswordBearer
from bson import ObjectId

password_hash = PasswordHash.recommended()

def hash_password(password):
    return password_hash.hash(password)

def verify_password(plain_password,hashed_password):
    return password_hash.verify(plain_password, hashed_password)

def create_access_token(data):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm="HS256")
    return encoded_jwt

def verify_access_token(token):
    
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=["HS256"]
        )
        return payload
    except InvalidTokenError:
        return None
    
def generate_email_verification_token():
    generated_OTP= 100000 + secrets.randbelow(900000)
    return str(generated_OTP)

def generate_phone_verification_token():
    generated_OTP = 100000 + secrets.randbelow(900000)
    return str(generated_OTP)

def hash_verification_token(token):
    hashed_code = hmac.new(
        OTP_HASH_SECRET.encode(),
        token.encode(),
        hashlib.sha256
    ).hexdigest()
    
    return hashed_code

def hash_phone_verification_token(token):
    hashed_code = hmac.new(
        OTP_HASH_SECRET.encode(),
        token.encode(),
        hashlib.sha256
    ).hexdigest()

    return hashed_code

async def create_email_verification_token(user_id):
    now = datetime.now(timezone.utc)
    one_hour_ago = now - timedelta(hours=1)
    recent_requests = await email_verification_tokens_collection.count_documents(
        {"user_id":user_id,
         "created_at":{"$gte": one_hour_ago}
         }
    )
    
    if recent_requests >= 5:
        raise HTTPException(
            status_code=429,
            detail="You can request a maximum of 5 OTPs per hour."
    )
    
    latest_request = await email_verification_tokens_collection.find_one(
        {"user_id": user_id},
        sort=[("created_at", -1)]
    )
    if latest_request is not None:
        time_passed = now - latest_request["created_at"]
        
        if time_passed < timedelta(seconds=60):
            raise HTTPException(
                status_code=429,
                detail="Please wait 60 seconds before requesting another OTP."
            )
        
        
    await email_verification_tokens_collection.update_many(
        {"user_id": user_id, "used_at": None},
        {"$set": {"used_at": datetime.now(timezone.utc)}}
    )
    token=generate_email_verification_token()
    token_hash=hash_verification_token(token)
    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(minutes=30)
    token_document={
    "user_id": user_id,
    "token_hash": token_hash,
    "created_at": created_at,
    "expires_at": expires_at,
    "used_at": None,
    "attempts":0
    }
    await email_verification_tokens_collection.insert_one(token_document)
    
    return token

async def create_phone_verification_token(user_id):
    now = datetime.now(timezone.utc)
    one_hour_ago = now - timedelta(hours=1)

    recent_requests = await phone_verification_tokens_collection.count_documents(
        {
            "user_id": user_id,
            "created_at": {"$gte": one_hour_ago}
        }
    )
    
    if recent_requests >= 5:
        raise HTTPException(
            status_code=429,
            detail="You can request a maximum of 5 phone OTPs per hour."
        )

    latest_request = await phone_verification_tokens_collection.find_one(
        {"user_id": user_id},
        sort=[("created_at", -1)]
    )
    
    if latest_request is not None:
        time_passed = now - latest_request["created_at"]

        if time_passed < timedelta(seconds=60):
            raise HTTPException(
                status_code=429,
                detail="Please wait 60 seconds before requesting another phone OTP."
            )

    await phone_verification_tokens_collection.update_many(
        {
            "user_id": user_id,
            "used_at": None
        },
        {
            "$set": {
                "used_at": now
            }
        }
    )
    
    await phone_verification_tokens_collection.update_many(
        {
            "user_id": user_id,
            "used_at": None
        },
        {
            "$set": {
                "used_at": now
            }
        }
    )
    
    token = generate_phone_verification_token()
    token_hash = hash_phone_verification_token(token)

    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(minutes=10)
    
    token_document = {
        "user_id": user_id,
        "token_hash": token_hash,
        "created_at": created_at,
        "expires_at": expires_at,
        "used_at": None,
        "attempts": 0
    }

    await phone_verification_tokens_collection.insert_one(token_document)
    return token


async def verify_phone_token(user_id, token):
    matching_token = await phone_verification_tokens_collection.find_one(
        {"user_id": user_id, "used_at": None},
        sort=[("created_at", -1)]
    )

    if matching_token is None:
        return None

    now = datetime.now(timezone.utc)

    if now >= matching_token["expires_at"]:
        return None

    if matching_token["attempts"] >= 5:
        return None

    submitted_hash = hash_phone_verification_token(token)

    if not hmac.compare_digest(
        submitted_hash,
        matching_token["token_hash"]
    ):
        await phone_verification_tokens_collection.update_one(
            {
                "_id": matching_token["_id"],
                "used_at": None,
                "attempts": {"$lt": 5}
            },
            {
                "$inc": {"attempts": 1}
            }
        )
        return None

    result = await phone_verification_tokens_collection.update_one(
        {
            "_id": matching_token["_id"],
            "used_at": None,
            "expires_at": {"$gt": now},
            "attempts": {"$lt": 5}
        },
        {
            "$set": {"used_at": now}
        }
    )

    if result.modified_count == 0:
        return None

    return matching_token["user_id"]

    

async def verify_email_token(user_id, token, session=None):
    matching_token = await email_verification_tokens_collection.find_one(
        {"user_id": user_id, "used_at": None},
        sort=[("created_at", -1)],
        session=session
    )

    if matching_token is None:
        return None

    now = datetime.now(timezone.utc)

    if now >= matching_token["expires_at"]:
        return None

    if matching_token["attempts"] >= 5:
        return None

    submitted_hash = hash_verification_token(token)

    if not hmac.compare_digest(submitted_hash, matching_token["token_hash"]):
        await email_verification_tokens_collection.update_one(
            {
                "_id": matching_token["_id"],
                "used_at": None,
                "attempts": {"$lt": 5}
            },
            {
                "$inc": {"attempts": 1}
            },
            session=session
        )

        return None

    result = await email_verification_tokens_collection.update_one(
        {
            "_id": matching_token["_id"],
            "used_at": None,
            "expires_at": {"$gt": now},
            "attempts": {"$lt": 5}
        },
        {
            "$set": {
                "used_at": now
            }
        },
        session=session
    )

    if result.modified_count == 0:
        return None

    return matching_token["user_id"]


def generate_refresh_token():
    token_generated=secrets.token_urlsafe(32)
    return token_generated

def hash_refresh_token(token):
    hash_code=hashlib.sha256(token.encode())
    hashed_code=hash_code.hexdigest()
    return hashed_code

async def create_refresh_token(user_id):
    token = generate_refresh_token()
    token_hash = hash_refresh_token(token)
    created_at=datetime.now(timezone.utc)
    expires_at= created_at + timedelta(days=7)
    token_document={
        "user_id":user_id,
        "token_hash":token_hash,
        "created_at":created_at,
        "expires_at":expires_at,
        "revoked_at":None
    }
    await refresh_tokens_collection.insert_one(token_document)
    
    return token

async def verify_refresh_token(token):
    token_hash = hash_refresh_token(token)
    token_filter = {
    "token_hash": token_hash,
    "revoked_at": None,
    "expires_at": {"$gt": datetime.now(timezone.utc)}
    }
    matching_token= await refresh_tokens_collection.find_one_and_update(
        token_filter,
        {
            "$set":{
                "revoked_at":datetime.now(timezone.utc)
            }
        },
        return_document= ReturnDocument.AFTER
    )
    
    if matching_token is None:
        return None
    
    return matching_token["user_id"]

def generate_password_reset_token():
    return secrets.token_urlsafe(32)

def hash_password_reset_token(token):
    return hashlib.sha256(token.encode()).hexdigest()

async def create_password_reset_token(user_id):
    now = datetime.now(timezone.utc)
    expires_at= now + timedelta(minutes=30)
    token = generate_password_reset_token()
    token_hash = hash_password_reset_token(token)
    token_document={
        "user_id":user_id,
        "token_hash":token_hash,
        "created_at":now,
        "expires_at":expires_at,
        "used_at":None
    }
    
    await password_reset_tokens_collection.update_many(
        {"user_id": user_id, "used_at": None},
        {"$set": {"used_at": now}}
    )
    
    await password_reset_tokens_collection.insert_one(token_document)
    
    return token
    
async def verify_password_reset_token(token):
    now = datetime.now(timezone.utc)
    token_hash = hash_password_reset_token(token)
    token_filter = {
        "token_hash": token_hash,
        "used_at": None,
        "expires_at": {"$gt": now}
    }
    matching_token = await password_reset_tokens_collection.find_one_and_update(
    token_filter,
    {
        "$set": {
            "used_at": now
        }
    },
    return_document=ReturnDocument.AFTER
    )
    
    if matching_token is None:
        return None
    
    return matching_token["user_id"]


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = verify_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user_id = payload.get("sub")

    if not user_id or not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user = await users_collection.find_one({
        "_id": ObjectId(user_id)
    })

    if not user or user.get("account_status") != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or account inactive",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return user
