
import hashlib
import hmac
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import razorpay

from starlette.concurrency import run_in_threadpool

from app.core.config import (
    RAZORPAY_KEY_ID,
    RAZORPAY_KEY_SECRET,
    RAZORPAY_WEBHOOK_SECRET
)


def get_razorpay_client():
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise RuntimeError("Razorpay credentials are not configured")

    return razorpay.Client(
        auth=(
            RAZORPAY_KEY_ID,
            RAZORPAY_KEY_SECRET
        )
    )


async def create_razorpay_order(
    amount: float,
    receipt: str,
    notes: dict | None = None
):
    try:
        amount_decimal = Decimal(str(amount))

        if not amount_decimal.is_finite():
            raise ValueError("Payment amount must be a finite number")

        amount_decimal = amount_decimal.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

    except (InvalidOperation, ValueError):
        raise ValueError("Invalid payment amount")

    if amount_decimal <= 0:
        raise ValueError("Payment amount must be positive")

    if not receipt or len(receipt) > 40:
        raise ValueError("Receipt must contain between 1 and 40 characters")

    amount_paise = int(amount_decimal * 100)

    client = get_razorpay_client()

    order = await run_in_threadpool(
        client.order.create,
        {
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt,
            "notes": notes or {}
        }
    )

    return order


async def verify_razorpay_payment(
    order_id: str,
    payment_id: str,
    signature: str
):
    if not order_id or not payment_id or not signature:
        return False

    client = get_razorpay_client()

    try:
        await run_in_threadpool(
            client.utility.verify_payment_signature,
            {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature
            }
        )
        return True

    except razorpay.errors.SignatureVerificationError:
        return False


def verify_razorpay_webhook(
    payload: bytes,
    signature: str
):
    if not RAZORPAY_WEBHOOK_SECRET or not signature:
        return False

    expected_signature = hmac.new(
        RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(
        expected_signature,
        signature
    )
