import resend
from html import escape
from urllib.parse import urlencode

from app.core.config import RESEND_API_KEY, FRONTEND_URL


if RESEND_API_KEY:
    resend.api_key = RESEND_API_KEY


SENDER_EMAIL = "MedCore HMS <onboarding@resend.dev>"


async def send_verification_email(email: str, otp: str):
    params = {
        "from": SENDER_EMAIL,
        "to": [email],
        "subject": "Verify your MedCore HMS account",
        "html": f"""
            <h2>Welcome to MedCore HMS!</h2>
            <p>Your email verification code is:</p>
            <h1>{escape(otp)}</h1>
            <p>This code expires in 30 minutes.</p>
            <p>If you did not create this account, ignore this email.</p>
        """
    }

    return await resend.Emails.send_async(params)


async def send_password_reset_email(email: str, token: str):
    reset_link = (
        f"{FRONTEND_URL}/reset-password?"
        f"{urlencode({'token': token})}"
    )

    params = {
        "from": SENDER_EMAIL,
        "to": [email],
        "subject": "Reset your MedCore HMS password",
        "html": f"""
            <h2>Password Reset Request</h2>
            <p>We received a request to reset your MedCore HMS password.</p>
            <p>Click the link below to reset your password:</p>
            <a href="{escape(reset_link, quote=True)}">Reset Password</a>
            <p>This link expires in 30 minutes.</p>
            <p>If you did not request a password reset, ignore this email.</p>
        """
    }

    return await resend.Emails.send_async(params)


async def send_notification_email(
    email: str,
    subject: str,
    title: str,
    message: str
):
    params = {
        "from": SENDER_EMAIL,
        "to": [email],
        "subject": subject,
        "html": f"""
            <div style="font-family: Arial, sans-serif;">
                <h2>{escape(title)}</h2>
                <p>{escape(message)}</p>
                <p>Regards,<br>MedCore HMS Team</p>
            </div>
        """
    }

    return await resend.Emails.send_async(params)
