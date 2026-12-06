import logging
from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from decimal import Decimal, ROUND_HALF_UP
from app.core.database import (
    invoices_collection,
    patients_collection,
    encounters_collection
)
from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.core.audit import create_audit_log
from app.core.notification_service import create_notification
from app.models.invoice import InvoiceCreate, InvoiceUpdate


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/billing",
    tags=["Billing"]
)


async def notify_invoice_issued(invoice):
    try:
        patient = await patients_collection.find_one({
            "_id": invoice["patient_id"],
            "hospital_id": invoice["hospital_id"],
            "is_deleted": False
        })

        if not patient or not patient.get("user_id"):
            return

        recipient_id = patient["user_id"]
        invoice_id = invoice["_id"]

        await create_notification(
            hospital_id=invoice["hospital_id"],
            recipient_id=recipient_id,
            notification_type="invoice_issued",
            title="New invoice issued",
            message=(
                f"Invoice {invoice['invoice_number']} has been issued. "
                f"Amount due: {invoice['currency']} {invoice['balance_due']:.2f}."
            ),
            data={
                "invoice_id": str(invoice_id),
                "invoice_number": invoice["invoice_number"],
                "patient_id": str(invoice["patient_id"]),
                "total_amount": invoice["total_amount"],
                "balance_due": invoice["balance_due"],
                "currency": invoice["currency"]
            },
            dedupe_key=f"invoice:{invoice_id}:issued:{recipient_id}"
        )
    except Exception:
        logger.exception(
            "Failed to send invoice-issued notification for invoice %s",
            invoice.get("_id")
        )



def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(
            status_code=400,
            detail="Invalid ID"
        )
    return ObjectId(value)


def calculate_invoice_totals(line_items, discount_amount, tax_amount):
    subtotal = sum(
        (
            Decimal(str(item["unit_price"])) * item["quantity"]
            for item in line_items
        ),
        Decimal("0")
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    discount = Decimal(str(discount_amount))
    tax = Decimal(str(tax_amount))

    if discount > subtotal:
        raise HTTPException(
            status_code=400,
            detail="Discount cannot exceed subtotal"
        )

    total = (subtotal - discount + tax).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    return float(subtotal), float(total)


def serialize_invoice(invoice):
    return {
        "id": str(invoice["_id"]),
        "hospital_id": str(invoice["hospital_id"]),
        "patient_id": str(invoice["patient_id"]),
        "encounter_id": (
            str(invoice["encounter_id"])
            if invoice.get("encounter_id") else None
        ),
        "invoice_number": invoice["invoice_number"],
        "line_items": invoice["line_items"],
        "subtotal": invoice["subtotal"],
        "discount_amount": invoice["discount_amount"],
        "tax_amount": invoice["tax_amount"],
        "total_amount": invoice["total_amount"],
        "amount_paid": invoice["amount_paid"],
        "balance_due": invoice["balance_due"],
        "currency": invoice["currency"],
        "status": invoice["status"],
        "notes": invoice.get("notes"),
        "created_at": invoice["created_at"],
        "updated_at": invoice["updated_at"],
        "finalised_at": invoice.get("finalised_at")
    }


def can_manage_billing(user):
    role = user["role"]

    return (
        role == "receptionist"
        and has_permission(role, "invoices:create")
    ) or (
        role == "hospital_admin"
        and has_permission(role, "billing_config:manage")
    )


def can_read_billing(user):
    role = user["role"]

    return (
        can_manage_billing(user)
        or (
            role == "accountant"
            and has_permission(role, "financial_reports:read")
        )
    )


def can_finalise_billing(user):
    role = user["role"]

    return (
        can_manage_billing(user)
        or (
            role == "accountant"
            and has_permission(role, "financial_reports:read")
        )
    )


def get_patient_invoice_scope(user):
    hospital_id = user.get("hospital_id")
    patient_id = user.get("patient_id")

    if not hospital_id or not patient_id:
        raise HTTPException(
            status_code=403,
            detail="Patient account is not linked to a hospital record"
        )

    if isinstance(patient_id, str):
        patient_id = validate_object_id(patient_id)

    return {
        "hospital_id": hospital_id,
        "patient_id": patient_id,
        "status": {"$in": ["issued", "partially_paid", "paid"]}
    }


@router.post(
    "/invoices",
    status_code=status.HTTP_201_CREATED
)
async def create_invoice(
    invoice_data: InvoiceCreate,
    current_user: dict = Depends(get_current_user)
):
    if not can_manage_billing(current_user):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    patient = await patients_collection.find_one({
        "_id": invoice_data.patient_id,
        "hospital_id": hospital_id,
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    if invoice_data.encounter_id:
        encounter = await encounters_collection.find_one({
            "_id": invoice_data.encounter_id,
            "hospital_id": hospital_id,
            "patient_id": invoice_data.patient_id
        })

        if not encounter:
            raise HTTPException(
                status_code=404,
                detail="Patient encounter not found"
            )

    line_items = [
        item.model_dump()
        for item in invoice_data.line_items
    ]

    subtotal, total = calculate_invoice_totals(
        line_items,
        invoice_data.discount_amount,
        invoice_data.tax_amount
    )

    now = datetime.now(timezone.utc)
    invoice_id = ObjectId()

    invoice_number = (
        f"INV-{now.strftime('%Y%m%d')}-{invoice_id}"
    )

    invoice = {
        "_id": invoice_id,
        "hospital_id": hospital_id,
        "patient_id": invoice_data.patient_id,
        "encounter_id": invoice_data.encounter_id,
        "invoice_number": invoice_number,
        "line_items": line_items,
        "subtotal": subtotal,
        "discount_amount": invoice_data.discount_amount,
        "tax_amount": invoice_data.tax_amount,
        "total_amount": total,
        "amount_paid": 0,
        "balance_due": total,
        "currency": "INR",
        "status": "draft",
        "notes": invoice_data.notes,
        "created_by": current_user["_id"],
        "finalised_by": None,
        "created_at": now,
        "updated_at": now,
        "finalised_at": None
    }

    await invoices_collection.insert_one(invoice)

    await create_audit_log(
        user_id=current_user["_id"],
        action="invoice_created",
        resource_type="invoice",
        resource_id=invoice_id,
        details={
            "patient_id": str(invoice_data.patient_id),
            "total_amount": total
        }
    )

    return serialize_invoice(invoice)


@router.get("/invoices")
async def list_invoices(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    invoice_status: str | None = Query(
        default=None,
        alias="status"
    ),
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] == "patient":
        query = get_patient_invoice_scope(current_user)
    else:
        if not can_read_billing(current_user):
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )

        hospital_id = current_user.get("hospital_id")

        if not hospital_id:
            raise HTTPException(
                status_code=400,
                detail="Hospital not assigned"
            )

        query = {"hospital_id": hospital_id}

    if invoice_status:
        allowed_statuses = {
            "draft",
            "issued",
            "partially_paid",
            "paid",
            "cancelled"
        }

        if invoice_status not in allowed_statuses:
            raise HTTPException(
                status_code=400,
                detail="Invalid invoice status"
            )

        if current_user["role"] == "patient" and invoice_status not in {
            "issued",
            "partially_paid",
            "paid"
        }:
            raise HTTPException(
                status_code=400,
                detail="Invalid invoice status for patient access"
            )

        query["status"] = invoice_status

    total = await invoices_collection.count_documents(query)

    invoices = await invoices_collection.find(
        query
    ).sort(
        "created_at", -1
    ).skip(
        (page - 1) * limit
    ).limit(
        limit
    ).to_list(length=limit)

    return {
        "invoices": [
            serialize_invoice(invoice)
            for invoice in invoices
        ],
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": (total + limit - 1) // limit
        }
    }


@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] == "patient":
        query = get_patient_invoice_scope(current_user)
    else:
        if not can_read_billing(current_user):
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )

        hospital_id = current_user.get("hospital_id")

        if not hospital_id:
            raise HTTPException(
                status_code=400,
                detail="Hospital not assigned"
            )

        query = {"hospital_id": hospital_id}

    query["_id"] = validate_object_id(invoice_id)

    invoice = await invoices_collection.find_one(query)

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Invoice not found"
        )

    return serialize_invoice(invoice)


@router.put("/invoices/{invoice_id}")
async def update_invoice(
    invoice_id: str,
    update_data: InvoiceUpdate,
    current_user: dict = Depends(get_current_user)
):
    if not can_manage_billing(current_user):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    invoice_id = validate_object_id(invoice_id)

    invoice = await invoices_collection.find_one({
        "_id": invoice_id,
        "hospital_id": hospital_id,
        "status": "draft"
    })

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Draft invoice not found"
        )

    updates = update_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No fields provided"
        )

    for field, value in updates.items():
        if value is None:
            raise HTTPException(
                status_code=400,
                detail=f"{field} cannot be null"
            )

    line_items = updates.get(
        "line_items",
        invoice["line_items"]
    )

    if "line_items" in updates:
        line_items = [
            item.model_dump()
            for item in update_data.line_items
        ]

    discount = updates.get(
        "discount_amount",
        invoice["discount_amount"]
    )

    tax = updates.get(
        "tax_amount",
        invoice["tax_amount"]
    )

    subtotal, total = calculate_invoice_totals(
        line_items,
        discount,
        tax
    )

    now = datetime.now(timezone.utc)

    updates.update({
        "line_items": line_items,
        "subtotal": subtotal,
        "discount_amount": discount,
        "tax_amount": tax,
        "total_amount": total,
        "balance_due": float(
        (
            Decimal(str(total))
            - Decimal(str(invoice["amount_paid"]))
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )
    ),
        "updated_at": now
    })

    result = await invoices_collection.update_one(
        {
            "_id": invoice_id,
            "hospital_id": hospital_id,
            "status": "draft"
        },
        {
            "$set": updates
        }
    )

    if result.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Invoice changed. Please retry"
        )

    updated_invoice = await invoices_collection.find_one({
        "_id": invoice_id,
        "hospital_id": hospital_id
    })

    await create_audit_log(
        user_id=current_user["_id"],
        action="invoice_updated",
        resource_type="invoice",
        resource_id=invoice_id
    )

    return serialize_invoice(updated_invoice)


@router.patch("/invoices/{invoice_id}/finalise")
async def finalise_invoice(
    invoice_id: str,
    current_user: dict = Depends(get_current_user)
):
    if not can_finalise_billing(current_user):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    invoice_id = validate_object_id(invoice_id)
    now = datetime.now(timezone.utc)

    result = await invoices_collection.update_one(
        {
            "_id": invoice_id,
            "hospital_id": hospital_id,
            "status": "draft"
        },
        {
            "$set": {
                "status": "issued",
                "finalised_by": current_user["_id"],
                "finalised_at": now,
                "updated_at": now
            }
        }
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Draft invoice not found"
        )

    await create_audit_log(
        user_id=current_user["_id"],
        action="invoice_finalised",
        resource_type="invoice",
        resource_id=invoice_id
    )

    invoice = await invoices_collection.find_one({
        "_id": invoice_id,
        "hospital_id": hospital_id
    })

    await notify_invoice_issued(invoice)

    return serialize_invoice(invoice)
