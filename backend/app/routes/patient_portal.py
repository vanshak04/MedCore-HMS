from datetime import datetime
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import (
    patients_collection,
    encounters_collection,
    vitals_collection,
    prescriptions_collection,
    lab_orders_collection,
    invoices_collection,
    payments_collection
)
from app.core.security import get_current_user


router = APIRouter(prefix="/patient-portal", tags=["Patient Portal"])


SENSITIVE_FIELDS = {
    "hospital_id",
    "user_id",
    "patient_id",
    "created_by",
    "updated_by",
    "finalised_by",
    "received_by",
    "password",
    "password_hash",
    "hashed_password",
    "access_token",
    "refresh_token",
    "token",
    "token_hash",
    "secret",
    "api_key",
    "gateway_order_id",
    "gateway_payment_id",
    "gateway_signature",
    "razorpay_order_id",
    "razorpay_payment_id",
    "razorpay_signature",
    "webhook_signature",
    "audit_logs",
    "internal_notes"
}


def serialize_document(document):
    if isinstance(document, ObjectId):
        return str(document)

    if isinstance(document, datetime):
        return document.isoformat()

    if isinstance(document, list):
        return [serialize_document(item) for item in document]

    if isinstance(document, dict):
        result = {}

        for key, value in document.items():
            if key in SENSITIVE_FIELDS:
                continue

            if key == "_id":
                result["id"] = str(value)
            else:
                result[key] = serialize_document(value)

        return result

    return document


def pagination_response(page, limit, total):
    return {
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": (total + limit - 1) // limit
    }


async def get_patient_profile(current_user):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Patient access only"
        )

    user_id = current_user.get("_id")

    if not isinstance(user_id, ObjectId):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user"
        )

    patient = await patients_collection.find_one({
        "user_id": user_id,
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found"
        )

    return patient


@router.get("/me")
async def get_portal_profile(
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    allowed_fields = {
        "full_name",
        "date_of_birth",
        "gender",
        "blood_group",
        "phone_number",
        "email",
        "address",
        "emergency_contact",
        "patient_number",
        "created_at"
    }

    profile = {
        key: serialize_document(value)
        for key, value in patient.items()
        if key in allowed_fields
    }

    profile["id"] = str(patient["_id"])

    return profile


@router.get("/records")
async def get_medical_records(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    query = {
        "hospital_id": patient["hospital_id"],
        "patient_id": patient["_id"]
    }

    skip = (page - 1) * limit

    encounters = await encounters_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total_encounters = await encounters_collection.count_documents(query)

    vitals = await vitals_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total_vitals = await vitals_collection.count_documents(query)

    return {
        "encounters": [
            serialize_document(item)
            for item in encounters
        ],
        "vitals": [
            serialize_document(item)
            for item in vitals
        ],
        "pagination": pagination_response(
            page, limit, total_encounters
        ),
        "vitals_pagination": pagination_response(
            page, limit, total_vitals
        )
    }


@router.get("/lab-reports")
async def get_patient_lab_reports(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    query = {
        "hospital_id": patient["hospital_id"],
        "patient_id": patient["_id"],
        "status": "approved"
    }

    skip = (page - 1) * limit

    reports = await lab_orders_collection.find(
        query
    ).sort(
        "updated_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total = await lab_orders_collection.count_documents(query)

    return {
        "items": [
            serialize_document(report)
            for report in reports
        ],
        "pagination": pagination_response(page, limit, total)
    }


@router.get("/prescriptions")
async def get_patient_prescriptions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    query = {
        "hospital_id": patient["hospital_id"],
        "patient_id": patient["_id"],
        "status": {"$ne": "cancelled"}
    }

    skip = (page - 1) * limit

    prescriptions = await prescriptions_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total = await prescriptions_collection.count_documents(query)

    return {
        "items": [
            serialize_document(item)
            for item in prescriptions
        ],
        "pagination": pagination_response(page, limit, total)
    }


@router.get("/invoices")
async def get_patient_invoices(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    query = {
        "hospital_id": patient["hospital_id"],
        "patient_id": patient["_id"],
        "status": {
            "$in": ["issued", "partially_paid", "paid"]
        }
    }

    skip = (page - 1) * limit

    invoices = await invoices_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total = await invoices_collection.count_documents(query)

    return {
        "items": [
            serialize_document(invoice)
            for invoice in invoices
        ],
        "pagination": pagination_response(page, limit, total)
    }


@router.get("/payments")
async def get_patient_payments(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    patient = await get_patient_profile(current_user)

    query = {
        "hospital_id": patient["hospital_id"],
        "patient_id": patient["_id"]
    }

    skip = (page - 1) * limit

    payments = await payments_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    total = await payments_collection.count_documents(query)

    return {
        "items": [
            serialize_document(payment)
            for payment in payments
        ],
        "pagination": pagination_response(page, limit, total)
    }
