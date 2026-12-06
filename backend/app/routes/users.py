from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.database import users_collection
from app.core.security import get_current_user
from app.core.audit import create_audit_log


router = APIRouter(prefix="/users", tags=["Users"])

SIGNATURE_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "doctor_signatures"
)

MAX_SIGNATURE_SIZE = 2 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@router.post("/doctor/signature", status_code=status.HTTP_200_OK)
async def upload_doctor_signature(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Only doctors can upload signatures"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    if file.content_type != "image/png":
        raise HTTPException(
            status_code=400,
            detail="Only PNG signature images are supported"
        )

    content = await file.read(MAX_SIGNATURE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty signature file"
        )

    if len(content) > MAX_SIGNATURE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Signature file cannot exceed 2 MB"
        )

    if not content.startswith(PNG_SIGNATURE):
        raise HTTPException(
            status_code=400,
            detail="Invalid PNG file"
        )

    doctor = await users_collection.find_one(
        {
            "_id": current_user["_id"],
            "role": "doctor",
            "hospital_id": hospital_id
        },
        {"signature_path": 1}
    )

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor account not found"
        )

    old_signature_path = doctor.get("signature_path")

    SIGNATURE_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid4().hex}.png"
    file_path = SIGNATURE_DIR / filename

    relative_path = f"uploads/doctor_signatures/{filename}"

    database_updated = False

    try:
        with open(file_path, "xb") as signature_file:
            signature_file.write(content)

        result = await users_collection.update_one(
            {
                "_id": current_user["_id"],
                "role": "doctor",
                "hospital_id": hospital_id
            },
            {
                "$set": {
                    "signature_path": relative_path
                }
            }
        )

        if result.matched_count != 1:
            raise HTTPException(
                status_code=404,
                detail="Doctor account not found"
            )

        database_updated = True

        await create_audit_log(
            user_id=current_user["_id"],
            action="doctor_signature_uploaded",
            resource_type="user",
            resource_id=current_user["_id"],
            details={
                "filename": filename,
                "format": "PNG"
            }
        )

    except Exception:
        if database_updated:
            if old_signature_path:
                await users_collection.update_one(
                    {"_id": current_user["_id"]},
                    {
                        "$set": {
                            "signature_path": old_signature_path
                        }
                    }
                )
            else:
                await users_collection.update_one(
                    {"_id": current_user["_id"]},
                    {"$unset": {"signature_path": ""}}
                )

        file_path.unlink(missing_ok=True)
        raise

    if old_signature_path:
        old_filename = Path(old_signature_path).name
        old_file = SIGNATURE_DIR / old_filename

        if old_file.parent == SIGNATURE_DIR:
            old_file.unlink(missing_ok=True)

    return {
        "message": "Doctor signature uploaded successfully",
        "signature_path": relative_path
    }
