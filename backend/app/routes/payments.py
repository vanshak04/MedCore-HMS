import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from app.core.database import client,invoices_collection,payments_collection,patients_collection
import logging
from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.core.audit import create_audit_log
from app.core.payment_gateway import create_razorpay_order,verify_razorpay_payment,verify_razorpay_webhook

from app.models.invoice import PaymentCreate
from app.core.notification_service import create_notification

router = APIRouter(
    prefix="/billing",
    tags=["Payments"]
)
logger = logging.getLogger(__name__)

class RazorpayVerification(BaseModel):
    razorpay_order_id: str = Field(min_length=1)
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)


def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(
            status_code=400,
            detail="Invalid ID"
        )
    return ObjectId(value)


def can_record_cash_payment(user):
    role = user["role"]

    return (
        role == "receptionist"
        and has_permission(role, "invoices:create")
    ) or (
        role == "accountant"
        and has_permission(role, "payments:reconcile")
    )


def serialize_payment(payment):
    return {
        "id": str(payment["_id"]),
        "hospital_id": str(payment["hospital_id"]),
        "invoice_id": str(payment["invoice_id"]),
        "patient_id": str(payment["patient_id"]),
        "amount": payment["amount"],
        "currency": payment["currency"],
        "payment_method": payment["payment_method"],
        "status": payment["status"],
        "transaction_reference": payment.get("transaction_reference"),
        "gateway_order_id": payment.get("gateway_order_id"),
        "gateway_payment_id": payment.get("gateway_payment_id"),
        "created_at": payment["created_at"],
        "updated_at": payment["updated_at"]
    }
    
def to_money(value):
    return Decimal(str(value)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

async def send_payment_notification(payment, hospital_id):
    try:
        patient = await patients_collection.find_one({
            "_id": payment["patient_id"],
            "hospital_id": hospital_id
        })

        if not patient or not patient.get("user_id"):
            return

        await create_notification(
            hospital_id=hospital_id,
            recipient_id=patient["user_id"],
            notification_type="payment_received",
            title="Payment Received",
            message=(
                f"Your payment of {payment['currency']} "
                f"{payment['amount']:.2f} has been received successfully."
            ),
            data={
                "payment_id": str(payment["_id"]),
                "invoice_id": str(payment["invoice_id"]),
                "amount": payment["amount"],
                "currency": payment["currency"]
            }
        )

    except Exception:
        logger.exception(
            "Failed to send payment notification for payment %s",
            payment.get("_id")
        )
        
async def complete_gateway_payment(
    gateway_order_id,
    gateway_payment_id,
    gateway_amount,
    gateway_currency
):
    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            payment = await payments_collection.find_one(
                {
                    "gateway_order_id": gateway_order_id,
                    "payment_method": "razorpay"
                },
                session=session
            )

            if not payment:
                raise ValueError("Payment record not found")

            if payment["status"] == "completed":
                if payment.get("gateway_payment_id") != gateway_payment_id:
                    raise ValueError("Order is already completed with a different payment")
                return "already_completed"

            if payment["status"] != "pending":
                raise ValueError("Payment is not pending")

            if payment.get("gateway_payment_id") not in (None, gateway_payment_id):
                raise ValueError("Payment is linked to a different gateway payment")

            existing_gateway_payment = await payments_collection.find_one(
                {
                    "gateway_payment_id": gateway_payment_id,
                    "_id": {"$ne": payment["_id"]}
                },
                session=session
            )

            if existing_gateway_payment:
                raise ValueError("Gateway payment is already associated with another record")

            try:
                received_amount = int(gateway_amount)
            except (TypeError, ValueError):
                raise ValueError("Invalid gateway payment amount")

            expected_amount = int(to_money(payment["amount"]) * 100)

            if received_amount != expected_amount:
                raise ValueError("Payment amount mismatch")

            if gateway_currency != payment["currency"]:
                raise ValueError("Payment currency mismatch")

            invoice = await invoices_collection.find_one(
                {
                    "_id": payment["invoice_id"],
                    "hospital_id": payment["hospital_id"],
                    "status": {
                        "$in": ["issued", "partially_paid"]
                    }
                },
                session=session
            )

            if not invoice:
                raise ValueError("Payable invoice not found")

            payment_amount = to_money(payment["amount"])
            current_balance = to_money(invoice["balance_due"])

            if payment_amount > current_balance:
                raise ValueError("Payment exceeds outstanding balance")

            payment_result = await payments_collection.update_one(
                {
                    "_id": payment["_id"],
                    "status": "pending",
                    "gateway_payment_id": payment.get("gateway_payment_id")
                },
                {
                    "$set": {
                        "status": "completed",
                        "gateway_payment_id": gateway_payment_id,
                        "transaction_reference": gateway_payment_id,
                        "updated_at": now
                    }
                },
                session=session
            )

            if payment_result.modified_count != 1:
                raise ValueError("Payment has already been processed")

            new_amount_paid = to_money(
                to_money(invoice["amount_paid"]) + payment_amount
            )

            new_balance = to_money(
                to_money(invoice["total_amount"]) - new_amount_paid
            )

            if new_balance < Decimal("0.00"):
                raise ValueError("Payment would exceed invoice total")

            new_invoice_status = (
                "paid" if new_balance == Decimal("0.00")
                else "partially_paid"
            )

            invoice_result = await invoices_collection.update_one(
                {
                    "_id": invoice["_id"],
                    "hospital_id": payment["hospital_id"],
                    "status": {
                        "$in": ["issued", "partially_paid"]
                    },
                    "balance_due": {
                        "$gte": float(payment_amount)
                    }
                },
                {
                    "$set": {
                        "amount_paid": float(new_amount_paid),
                        "balance_due": float(new_balance),
                        "status": new_invoice_status,
                        "updated_at": now
                    }
                },
                session=session
            )

            if invoice_result.modified_count != 1:
                raise ValueError("Invoice balance could not be updated")

            await create_audit_log(
                user_id=None,
                action="razorpay_payment_completed",
                resource_type="payment",
                resource_id=payment["_id"],
                details={
                    "invoice_id": str(payment["invoice_id"]),
                    "amount": payment["amount"],
                    "gateway_payment_id": gateway_payment_id
                },
                session=session
            )

    await send_payment_notification(
        payment,
        payment["hospital_id"]
    )

    return "completed"


@router.post(
    "/invoices/{invoice_id}/payments",
    status_code=status.HTTP_201_CREATED
)
async def create_payment(
    invoice_id: str,
    payment_data: PaymentCreate,
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    if payment_data.payment_method != "cash":
        raise HTTPException(
            status_code=400,
            detail="Use the Razorpay order endpoint for online payments"
        )

    if not can_record_cash_payment(current_user):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    invoice_id = validate_object_id(invoice_id)
    now = datetime.now(timezone.utc)

    payment_id = ObjectId()

    async with await client.start_session() as session:
        async with session.start_transaction():

            invoice = await invoices_collection.find_one(
                {
                    "_id": invoice_id,
                    "hospital_id": hospital_id,
                    "status": {
                        "$in": ["issued", "partially_paid"]
                    }
                },
                session=session
            )

            if not invoice:
                raise HTTPException(
                    status_code=404,
                    detail="Payable invoice not found"
                )

            if to_money(payment_data.amount) > to_money(invoice["balance_due"]):
                raise HTTPException(
                    status_code=409,
                    detail="Payment exceeds outstanding balance"
                )

            if payment_data.transaction_reference:
                raise HTTPException(
                    status_code=400,
                    detail="Cash payments cannot have a gateway reference"
                )

            payment = {
                "_id": payment_id,
                "hospital_id": hospital_id,
                "invoice_id": invoice_id,
                "patient_id": invoice["patient_id"],
                "amount": payment_data.amount,
                "currency": invoice["currency"],
                "payment_method": "cash",
                "status": "completed",
                "transaction_reference": None,
                "received_by": current_user["_id"],
                "created_at": now,
                "updated_at": now
            }

            await payments_collection.insert_one(
                payment,
                session=session
            )

            new_amount_paid = to_money(
                to_money(invoice["amount_paid"])
                + to_money(payment_data.amount)
            )

            new_balance = to_money(
                to_money(invoice["total_amount"])
                - new_amount_paid
            )

            new_invoice_status = (
                "paid" if new_balance == Decimal("0.00")
                else "partially_paid"
            )

            result = await invoices_collection.update_one(
                {
                    "_id": invoice_id,
                    "hospital_id": hospital_id,
                    "status": {
                        "$in": ["issued", "partially_paid"]
                    },
                    "balance_due": {
                        "$gte": payment_data.amount
                    }
                },
                {
                    "$set": {
                        "amount_paid": float(new_amount_paid),
                        "balance_due": float(new_balance),
                        "status": new_invoice_status,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=409,
                    detail="Invoice balance changed. Please retry."
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="payment_recorded",
                resource_type="payment",
                resource_id=payment_id,
                details={
                    "invoice_id": str(invoice_id),
                    "amount": payment_data.amount,
                    "method": "cash",
                    "status": "completed"
                },
                session=session
            )

    await send_payment_notification(
        payment,
        hospital_id
    )

    return serialize_payment(payment)


@router.post(
    "/invoices/{invoice_id}/razorpay-order",
    status_code=status.HTTP_201_CREATED
)
async def create_payment_order(
    invoice_id: str,
    payment_data: PaymentCreate,
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")
    patient_id = current_user.get("patient_id")

    if role != "patient" or not has_permission(
        role,
        "payments:manage:own"
    ):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    if not hospital_id or not patient_id:
        raise HTTPException(
            status_code=403,
            detail="Patient account is not linked to a hospital patient record"
        )

    if payment_data.payment_method != "razorpay":
        raise HTTPException(
            status_code=400,
            detail="Payment method must be razorpay"
        )

    invoice_id = validate_object_id(invoice_id)

    invoice = await invoices_collection.find_one(
        {
            "_id": invoice_id,
            "hospital_id": hospital_id,
            "patient_id": patient_id,
            "status": {
                "$in": ["issued", "partially_paid"]
            }
        }
    )

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Payable invoice not found"
        )

    amount = to_money(payment_data.amount)

    if amount > to_money(invoice["balance_due"]):
        raise HTTPException(
            status_code=409,
            detail="Payment exceeds outstanding balance"
        )

    payment_id = ObjectId()
    now = datetime.now(timezone.utc)

    payment = {
        "_id": payment_id,
        "hospital_id": hospital_id,
        "invoice_id": invoice_id,
        "patient_id": invoice["patient_id"],
        "amount": float(amount),
        "currency": invoice["currency"],
        "payment_method": "razorpay",
        "status": "pending",
        "transaction_reference": None,
        "gateway_order_id": None,
        "gateway_payment_id": None,
        "received_by": None,
        "created_at": now,
        "updated_at": now
    }

    try:
        await payments_collection.insert_one(payment)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="A pending online payment already exists for this invoice"
        )

    try:
        order = await create_razorpay_order(
            amount=float(amount),
            receipt=str(payment_id),
            notes={
                "invoice_id": str(invoice_id),
                "payment_id": str(payment_id)
            }
        )

        update_result = await payments_collection.update_one(
            {
                "_id": payment_id,
                "status": "pending",
                "gateway_order_id": None
            },
            {
                "$set": {
                    "gateway_order_id": order["id"],
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        if update_result.modified_count != 1:
            raise RuntimeError("Payment order could not be linked to its payment record")

    except Exception as error:
        logger.exception(
            "Failed to create or save Razorpay order for payment %s",
            payment_id
        )

        await payments_collection.update_one(
            {
                "_id": payment_id,
                "status": "pending"
            },
            {
                "$set": {
                    "status": "failed",
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        if isinstance(error, HTTPException):
            raise

        raise HTTPException(
            status_code=502,
            detail="Unable to create online payment order. Please try again."
        )

    payment["gateway_order_id"] = order["id"]
    payment["updated_at"] = datetime.now(timezone.utc)

    return {
        "payment": serialize_payment(payment),
        "razorpay_order": {
            "id": order["id"],
            "amount": order["amount"],
            "currency": order["currency"]
        }
    }


@router.post("/razorpay/verify")
async def verify_payment(
    verification: RazorpayVerification,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    hospital_id = current_user.get("hospital_id")
    patient_id = current_user.get("patient_id")

    if not hospital_id or not patient_id:
        raise HTTPException(
            status_code=403,
            detail="Patient account is not linked to a hospital patient record"
        )

    payment = await payments_collection.find_one(
        {
            "gateway_order_id": verification.razorpay_order_id,
            "patient_id": patient_id,
            "hospital_id": hospital_id,
            "payment_method": "razorpay"
        }
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment order not found"
        )

    if payment["status"] == "completed":
        if payment.get("gateway_payment_id") != verification.razorpay_payment_id:
            raise HTTPException(
                status_code=409,
                detail="Order is already completed with a different payment"
            )

        return {
            "message": "Payment has already been completed",
            "payment_id": str(payment["_id"]),
            "status": "completed"
        }

    if payment["status"] != "pending":
        raise HTTPException(
            status_code=409,
            detail="Payment is not pending"
        )

    if payment.get("gateway_payment_id") not in (
        None,
        verification.razorpay_payment_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Payment is linked to a different gateway payment"
        )

    is_valid = await verify_razorpay_payment(
        order_id=verification.razorpay_order_id,
        payment_id=verification.razorpay_payment_id,
        signature=verification.razorpay_signature
    )

    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail="Invalid Razorpay payment signature"
        )

    existing_gateway_payment = await payments_collection.find_one(
        {
            "gateway_payment_id": verification.razorpay_payment_id,
            "_id": {"$ne": payment["_id"]}
        }
    )

    if existing_gateway_payment:
        raise HTTPException(
            status_code=409,
            detail="Gateway payment is already associated with another record"
        )

    await payments_collection.update_one(
        {
            "_id": payment["_id"],
            "status": "pending",
            "$or": [
                {"gateway_payment_id": None},
                {"gateway_payment_id": verification.razorpay_payment_id}
            ]
        },
        {
            "$set": {
                "gateway_payment_id": verification.razorpay_payment_id,
                "updated_at": datetime.now(timezone.utc)
            }
        }
    )

    latest_payment = await payments_collection.find_one(
        {
            "_id": payment["_id"],
            "hospital_id": hospital_id,
            "patient_id": patient_id
        }
    )

    if not latest_payment:
        raise HTTPException(
            status_code=404,
            detail="Payment record not found"
        )

    return {
        "message": (
            "Payment has been completed"
            if latest_payment["status"] == "completed"
            else "Payment signature verified. Awaiting payment capture confirmation."
        ),
        "payment_id": str(payment["_id"]),
        "status": latest_payment["status"]
    }


@router.post("/razorpay/webhook")
async def razorpay_webhook(request: Request):
    payload = await request.body()

    signature = request.headers.get(
        "X-Razorpay-Signature"
    )

    if not verify_razorpay_webhook(payload, signature):
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook signature"
        )

    try:
        event_data = json.loads(payload)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload"
        )

    if event_data.get("event") != "payment.captured":
        return {
            "received": True,
            "message": "Event acknowledged"
        }

    payment_entity = (
        event_data.get("payload", {})
        .get("payment", {})
        .get("entity", {})
    )

    gateway_order_id = payment_entity.get("order_id")
    gateway_payment_id = payment_entity.get("id")
    gateway_amount = payment_entity.get("amount")
    gateway_currency = payment_entity.get("currency")

    if not all([
        gateway_order_id,
        gateway_payment_id,
        gateway_amount,
        gateway_currency
    ]):
        raise HTTPException(
            status_code=400,
            detail="Incomplete payment event"
        )

    try:
        result = await complete_gateway_payment(
            gateway_order_id=gateway_order_id,
            gateway_payment_id=gateway_payment_id,
            gateway_amount=gateway_amount,
            gateway_currency=gateway_currency
        )
    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return {
        "received": True,
        "payment_status": result
    }


@router.get("/invoices/{invoice_id}/payments")
async def get_invoice_payments(
    invoice_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    if role == "patient":
        if not has_permission(role, "payments:manage:own"):
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )
    elif role == "accountant":
        if not has_permission(role, "payments:reconcile"):
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )
    elif not can_record_cash_payment(current_user):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    invoice_id = validate_object_id(invoice_id)

    invoice_query = {
        "_id": invoice_id,
        "hospital_id": hospital_id
    }

    if role == "patient":
        patient_id = current_user.get("patient_id")

        if not patient_id:
            raise HTTPException(
                status_code=403,
                detail="Patient account is not linked to a hospital patient record"
            )

        invoice_query["patient_id"] = patient_id

    invoice = await invoices_collection.find_one(invoice_query)

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Invoice not found"
        )

    payment_query = {
        "invoice_id": invoice_id,
        "hospital_id": hospital_id
    }

    total = await payments_collection.count_documents(payment_query)

    payments = await payments_collection.find(
        payment_query
    ).sort(
        "created_at", -1
    ).skip(
        skip
    ).limit(
        limit
    ).to_list(length=limit)

    return {
        "payments": [
            serialize_payment(payment)
            for payment in payments
        ],
        "total": total,
        "limit": limit,
        "skip": skip
    }
