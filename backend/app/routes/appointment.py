from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
import logging
from datetime import datetime, timezone, timedelta, time
from bson import ObjectId
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.models.appointment import AppointmentCreate, AppointmentUpdate, PatientAppointmentCreate, PatientAppointmentReschedule

from app.core.database import (
    appointments_collection,
    patients_collection,
    users_collection,
    client,
    doctor_availability_collection,
    departments_collection,
    doctor_profiles_collection,
    encounters_collection
)

from app.core.dependencies import get_current_user
from app.core.permissions import has_permission
from app.core.audit import create_audit_log
from app.core.notification_service import create_notification


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"]
)

async def notify_appointment_participants(appointment, notification_type, title, message, event_key):
    try:
        hospital_id = appointment["hospital_id"]
        recipients = []

        patient = await patients_collection.find_one(
            {
                "_id": appointment["patient_id"],
                "hospital_id": hospital_id
            },
            {"user_id": 1}
        )

        if patient and patient.get("user_id"):
            recipients.append(patient["user_id"])

        if appointment.get("doctor_id"):
            recipients.append(appointment["doctor_id"])

        for recipient_id in set(recipients):
            try:
                await create_notification(
                    hospital_id=hospital_id,
                    recipient_id=recipient_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    data={
                        "appointment_id": str(appointment["_id"]),
                        "patient_id": str(appointment["patient_id"]),
                        "doctor_id": str(appointment.get("doctor_id")) if appointment.get("doctor_id") else None,
                        "scheduled_at": appointment["scheduled_at"].isoformat()
                    },
                    dedupe_key=f"appointment:{appointment['_id']}:{event_key}:{recipient_id}"
                )
            except Exception:
                logger.exception(
                    "Failed to send %s notification for appointment %s to user %s",
                    notification_type,
                    appointment.get("_id"),
                    recipient_id
                )
    except Exception:
        logger.exception(
            "Failed to prepare %s notifications for appointment %s",
            notification_type,
            appointment.get("_id") if isinstance(appointment, dict) else None
        )


def get_object_id(value, field_name="ID"):
    """Convert a value to MongoDB ObjectId and return a clean 400 on invalid input."""
    if isinstance(value, ObjectId):
        return value
    if not ObjectId.is_valid(str(value)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name}"
        )
    return ObjectId(str(value))

def serialize_mongo_value(value):
    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, dict):
        return {
            key: serialize_mongo_value(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            serialize_mongo_value(item)
            for item in value
        ]

    return value

def ensure_aware_datetime(value, field_name="Date/time"):
    """Reject naive datetimes so appointment comparisons are always timezone-safe."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must include a timezone"
        )
    return value.astimezone(timezone.utc)


def ensure_valid_duration(duration_minutes):
    if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, int) or duration_minutes <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment duration must be a positive number of minutes"
        )
    return duration_minutes


async def validate_doctor_working_hours(
    doctor_id,
    hospital_id,
    scheduled_at,
    ends_at,
    session=None
):
    scheduled_at = ensure_aware_datetime(scheduled_at, "Appointment start")
    ends_at = ensure_aware_datetime(ends_at, "Appointment end")

    if ends_at <= scheduled_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment end must be after its start"
        )

    availability = await doctor_availability_collection.find_one(
        {"doctor_id": doctor_id, "hospital_id": hospital_id},
        session=session
    )

    if availability is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor has not configured working hours"
        )

    try:
        doctor_timezone = ZoneInfo(availability["timezone"])
    except (KeyError, ZoneInfoNotFoundError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor availability contains an invalid timezone"
        )

    local_start = scheduled_at.astimezone(doctor_timezone)
    local_end = ends_at.astimezone(doctor_timezone)

    if local_start.date() != local_end.date():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appointment cannot extend beyond the doctor's working day"
        )

    weekday = local_start.weekday()
    weekly_schedule = availability.get("weekly_schedule", [])
    working_day = next(
        (day for day in weekly_schedule if day.get("weekday") == weekday),
        None
    )

    if working_day is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor is not available on this weekday"
        )

    appointment_start = local_start.time().replace(tzinfo=None)
    appointment_end = local_end.time().replace(tzinfo=None)

    try:
        is_within_working_period = any(
            appointment_start >= time.fromisoformat(period["start_time"])
            and appointment_end <= time.fromisoformat(period["end_time"])
            for period in working_day.get("periods", [])
        )
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor availability contains an invalid working-hours configuration"
        )

    if not is_within_working_period:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appointment is outside the doctor's working hours"
        )

        
@router.post("/book", status_code=status.HTTP_201_CREATED)
async def book_own_appointment(
    appointment_data: PatientAppointmentCreate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can book their own appointments"
        )

    if not has_permission(current_user["role"], "appointments:book:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to book appointments"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    hospital_id = patient["hospital_id"]
    doctor_id = get_object_id(appointment_data.doctor_id, "doctor ID")

    scheduled_at = ensure_aware_datetime(appointment_data.scheduled_at, "Appointment start")
    duration_minutes = ensure_valid_duration(appointment_data.duration_minutes)
    if scheduled_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Appointments must be booked for a future time")
    ends_at = scheduled_at + timedelta(minutes=duration_minutes)

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            doctor = await users_collection.find_one(
                {
                    "_id": doctor_id,
                    "hospital_id": hospital_id,
                    "role": "doctor",
                    "account_status": "active"
                },
                session=session
            )

            if doctor is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Active doctor not found in your hospital"
                )
            
            department_id = get_object_id(appointment_data.department_id, "department ID")

            department = await departments_collection.find_one(
                {
                    "_id": department_id,
                    "hospital_id": hospital_id,
                    "status": "active"
                },
                session=session
            )

            if department is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Active department not found in your hospital"
                )

            doctor_profile = await doctor_profiles_collection.find_one(
                {
                    "hospital_id": hospital_id,
                    "user_id": doctor_id,
                    "department_ids": department_id
                },
                session=session
            )

            if doctor_profile is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected doctor is not assigned to this department"
                )
            await validate_doctor_working_hours(
                doctor_id=doctor_id,
                hospital_id=hospital_id,
                scheduled_at=scheduled_at,
                ends_at=ends_at,
                session=session
            )
            
            lock_result = await doctor_availability_collection.update_one(
                {
                    "doctor_id": doctor_id,
                    "hospital_id": hospital_id
                },
                {
                    "$inc": {"booking_version": 1}
                },
                session=session
            )

            if lock_result.modified_count != 1:
                raise HTTPException(
                    status_code=409,
                    detail="Could not secure the doctor's booking schedule. Please retry."
                )
    
            conflict = await appointments_collection.find_one(
                {
                    "hospital_id": hospital_id,
                    "doctor_id": doctor_id,
                    "status": {"$nin": ["CANCELLED", "NO_SHOW"]},
                    "scheduled_at": {"$lt": ends_at},
                    "ends_at": {"$gt": scheduled_at}
                },
                session=session
            )

            if conflict:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Doctor already has an appointment during this time"
                )

            appointment_document = {
                "hospital_id": hospital_id,
                "patient_id": patient["_id"],
                "doctor_id": doctor_id,
                "department_id": department_id,
                "created_by": current_user["_id"],
                "scheduled_at": scheduled_at,
                "ends_at": ends_at,
                "duration_minutes": duration_minutes,
                "reason": appointment_data.reason,
                "appointment_type": "NORMAL",
                "status": "PENDING",
                "created_at": now,
                "updated_at": now
            }

            result = await appointments_collection.insert_one(
                appointment_document,
                session=session
            )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="CREATE",
                resource="appointment",
                resource_id=str(result.inserted_id),
                request=request,
                details={
                    "booking_type": "patient_self_booking",
                    "hospital_id": str(hospital_id),
                    "patient_id": str(patient["_id"]),
                    "doctor_id": str(doctor_id),
                    "scheduled_at": scheduled_at.isoformat()
                },
                session=session
            )

            appointment_document["_id"] = result.inserted_id
            return appointment_document

        created_appointment = await session.with_transaction(transaction_callback)

    await notify_appointment_participants(
        created_appointment,
        "appointment_booked",
        "Appointment Booked",
        "Your appointment has been booked and is awaiting confirmation.",
        "booked"
    )

    return {
        "message": "Appointment booked successfully",
        "appointment": created_appointment
    }
            
@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_appointment(
    appointment_data: AppointmentCreate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

   
    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to manage appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    patient_id = get_object_id(appointment_data.patient_id, "patient ID")
    doctor_id = get_object_id(appointment_data.doctor_id, "doctor ID")

    scheduled_at = ensure_aware_datetime(appointment_data.scheduled_at, "Appointment start")
    duration_minutes = ensure_valid_duration(appointment_data.duration_minutes)
    ends_at = scheduled_at + timedelta(minutes=duration_minutes)

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

           
                patient = await patients_collection.find_one(
                    {
                        "_id": patient_id,
                        "hospital_id": hospital_id,
                        "is_deleted": False,
                    },
                    session=session
                )

                if patient is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Patient not found in your hospital"
                    )

                
                doctor = await users_collection.find_one(
                    {
                        "_id": doctor_id,
                        "hospital_id": hospital_id,
                        "role": "doctor",
                        "is_deleted": False,
                        "account_status": "active"
                    },
                    session=session
                )

                if doctor is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Active doctor not found in your hospital"
                    )
                
                department_id = get_object_id(appointment_data.department_id, "department ID")

                department = await departments_collection.find_one(
                    {
                        "_id": department_id,
                        "hospital_id": hospital_id,
                        "status": "active"
                    },
                    session=session
                )

                if department is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Active department not found in your hospital"
                    )

                doctor_profile = await doctor_profiles_collection.find_one(
                    {
                        "hospital_id": hospital_id,
                        "user_id": doctor_id,
                        "department_ids": department_id
                    },
                    session=session
                )

                if doctor_profile is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Selected doctor is not assigned to this department"
                    )

                await validate_doctor_working_hours(
                    doctor_id=doctor_id,
                    hospital_id=hospital_id,
                    scheduled_at=scheduled_at,
                    ends_at=ends_at,
                    session=session
                )

                lock_result = await doctor_availability_collection.update_one(
                    {
                        "doctor_id": doctor_id,
                        "hospital_id": hospital_id
                    },
                    {
                        "$inc": {"booking_version": 1}
                    },
                    session=session
                )

                if lock_result.modified_count != 1:
                    raise HTTPException(
                        status_code=409,
                        detail="Could not secure the doctor's booking schedule. Please retry."
                    )
            
                conflicting_appointment = await appointments_collection.find_one(
                    {
                        "hospital_id": hospital_id,
                        "doctor_id": doctor_id,
                        "status": {"$nin": ["CANCELLED", "NO_SHOW"]},
                        "scheduled_at": {"$lt": ends_at},
                        "ends_at": {"$gt": scheduled_at}
                    },
                    session=session
                )

                if conflicting_appointment:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Doctor already has an appointment during this time"
                    )

                
                appointment_document = {
                    "hospital_id": hospital_id,
                    "patient_id": patient_id,
                    "doctor_id": doctor_id,
                    "department_id": department_id,
                    "created_by": current_user["_id"],
                    "scheduled_at": scheduled_at,
                    "ends_at": ends_at,
                    "duration_minutes": duration_minutes,
                    "reason": appointment_data.reason,
                    "appointment_type": appointment_data.appointment_type,
                    "status": "PENDING",
                    "created_at": now,
                    "updated_at": now
                }

                result = await appointments_collection.insert_one(
                    appointment_document,
                    session=session
                )

                
                await create_audit_log(
                    user_id=str(current_user["_id"]),
                    action="CREATE",
                    resource="appointment",
                    resource_id=str(result.inserted_id),
                    request=request,
                    details={
                        "hospital_id": str(hospital_id),
                        "patient_id": str(patient_id),
                        "doctor_id": str(doctor_id),
                        "scheduled_at": scheduled_at.isoformat()
                    },
                    session=session
                )
                appointment_document["_id"] = result.inserted_id
                return appointment_document

        created_appointment = await session.with_transaction(transaction_callback)

    await notify_appointment_participants(
        created_appointment,
        "appointment_booked",
        "New Appointment",
        "A new appointment has been scheduled for you.",
        "created"
    )

    return {
        "message": "Appointment created successfully",
        "appointment": created_appointment
    }
    
@router.get("/")
async def get_appointments(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    appointment_status: str | None = Query(
        default=None,
        pattern="^(PENDING|CONFIRMED|IN_PROGRESS|COMPLETED|CANCELLED|NO_SHOW)$"
    ),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if start_date and (
        start_date.tzinfo is None or start_date.utcoffset() is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must include a timezone"
        )

    if end_date and (
        end_date.tzinfo is None or end_date.utcoffset() is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date must include a timezone"
        )

    if start_date and end_date and start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date must be after start date"
        )

    query = {
        "hospital_id": hospital_id
    }

    if appointment_status:
        query["status"] = appointment_status

    if start_date or end_date:
        query["scheduled_at"] = {}

        if start_date:
            query["scheduled_at"]["$gte"] = start_date

        if end_date:
            query["scheduled_at"]["$lt"] = end_date

    skip = (page - 1) * limit

    total = await appointments_collection.count_documents(query)

    cursor = appointments_collection.find(query).sort(
        [
            ("scheduled_at", 1),
            ("_id", 1)
        ]
    ).skip(skip).limit(limit)

    appointments = await cursor.to_list(length=limit)

    total_pages = (total + limit - 1) // limit

    return {
        "appointments": appointments,
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": total_pages
    }
    
@router.patch("/{appointment_id}")
async def update_appointment(
    appointment_id: str,
    appointment_data: AppointmentUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    update_data = appointment_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update fields provided"
        )

    allowed_update_fields = {"scheduled_at", "duration_minutes", "reason"}
    disallowed_fields = set(update_data) - allowed_update_fields
    if disallowed_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "These fields cannot be changed through this endpoint: "
                + ", ".join(sorted(disallowed_fields))
            )
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):
            transaction_update_data = dict(update_data)

            appointment = await appointments_collection.find_one(
                {
                    "_id": ObjectId(appointment_id),
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] in ["COMPLETED", "CANCELLED", "NO_SHOW"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Completed or cancelled appointments cannot be updated"
                )

            scheduled_at = transaction_update_data.get(
                "scheduled_at",
                appointment["scheduled_at"]
            )

            if "scheduled_at" in transaction_update_data:
                scheduled_at = ensure_aware_datetime(scheduled_at, "Appointment start")
            elif scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
                # PyMongo may decode BSON dates as naive UTC unless tz_aware=True.
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

            duration_minutes = transaction_update_data.get(
                "duration_minutes",
                appointment["duration_minutes"]
            )
            duration_minutes = ensure_valid_duration(duration_minutes)
            ends_at = scheduled_at + timedelta(minutes=duration_minutes)

            if "scheduled_at" in transaction_update_data or "duration_minutes" in transaction_update_data:
                if scheduled_at <= now:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Appointments must be rescheduled to a future time"
                    )

                await validate_doctor_working_hours(
                    doctor_id=appointment["doctor_id"],
                    hospital_id=hospital_id,
                    scheduled_at=scheduled_at,
                    ends_at=ends_at,
                    session=session
                )
                
                lock_result = await doctor_availability_collection.update_one(
                    {
                        "doctor_id": appointment["doctor_id"],
                        "hospital_id": hospital_id
                    },
                    {
                        "$inc": {"booking_version": 1}
                    },
                    session=session
                )

                if lock_result.modified_count != 1:
                    raise HTTPException(
                        status_code=409,
                        detail="Could not secure the doctor's booking schedule. Please retry."
                    )
                conflict = await appointments_collection.find_one(
                    {
                        "hospital_id": hospital_id,
                        "doctor_id": appointment["doctor_id"],
                        "_id": {"$ne": appointment["_id"]},
                        "status": {"$nin": ["CANCELLED", "NO_SHOW"]},
                        "scheduled_at": {"$lt": ends_at},
                        "ends_at": {"$gt": scheduled_at}
                    },
                    session=session
                )

                if conflict:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Doctor already has an appointment during this time"
                    )

                transaction_update_data["scheduled_at"] = scheduled_at
                transaction_update_data["ends_at"] = ends_at

            transaction_update_data["updated_at"] = now

            result = await appointments_collection.update_one(
                {
                    "_id": appointment["_id"],
                    "hospital_id": hospital_id,
                    "status": appointment["status"]
                },
                {
                    "$set": transaction_update_data
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be updated because it changed concurrently"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="UPDATE",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "updated_fields": list(transaction_update_data.keys())
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    updated_appointment = await appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "hospital_id": hospital_id}
    )

    if "scheduled_at" in update_data or "duration_minutes" in update_data:
        await notify_appointment_participants(
            updated_appointment,
            "appointment_rescheduled",
            "Appointment Rescheduled",
            "Your appointment schedule has been changed.",
            f"rescheduled:{updated_appointment['updated_at'].isoformat()}"
        )

    return {
        "message": "Appointment updated successfully",
        "appointment": updated_appointment
    }
    
@router.patch("/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to cancel appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": ObjectId(appointment_id),
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] == "CANCELLED":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment is already cancelled"
                )

            if appointment["status"] not in ["PENDING", "CONFIRMED"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only pending or confirmed appointments can be cancelled"
                )

            cancel_result = await appointments_collection.update_one(
                {
                    "_id": appointment["_id"],
                    "hospital_id": hospital_id,
                    "status": appointment["status"]
                },
                {
                    "$set": {
                        "status": "CANCELLED",
                        "updated_at": now
                    }
                },
                session=session
            )

            if cancel_result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be cancelled because its status changed"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="CANCEL",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_status": appointment["status"]
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    cancelled_appointment = await appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "hospital_id": hospital_id}
    )

    await notify_appointment_participants(
        cancelled_appointment,
        "appointment_cancelled",
        "Appointment Cancelled",
        "Your appointment has been cancelled.",
        "cancelled"
    )

    return {
        "message": "Appointment cancelled successfully",
        "appointment": cancelled_appointment
    }
 
@router.get("/my-schedule")
async def get_doctor_schedule(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    appointment_status: str | None = Query(
        default=None,
        pattern="^(PENDING|CONFIRMED|IN_PROGRESS|COMPLETED|CANCELLED|NO_SHOW)$"
    ),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors can access this schedule"
        )

    if not has_permission(current_user["role"], "appointments:read:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view your schedule"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if start_date and (start_date.tzinfo is None or start_date.utcoffset() is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must include a timezone"
        )

    if end_date and (end_date.tzinfo is None or end_date.utcoffset() is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date must include a timezone"
        )

    if start_date and end_date and start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date must be after start date"
        )

    query = {
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"]
    }

    if appointment_status:
        query["status"] = appointment_status

    if start_date or end_date:
        query["scheduled_at"] = {}

        if start_date:
            query["scheduled_at"]["$gte"] = start_date

        if end_date:
            query["scheduled_at"]["$lt"] = end_date

    skip = (page - 1) * limit

    total = await appointments_collection.count_documents(query)

    cursor = appointments_collection.find(query).sort(
        [("scheduled_at", 1), ("_id", 1)]
    ).skip(skip).limit(limit)

    appointments = await cursor.to_list(length=limit)

    return {
        "appointments": appointments,
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": (total + limit - 1) // limit
    }
    

@router.get("/my-appointments")
async def get_patient_appointments(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    appointment_status: str | None = Query(
        default=None,
        pattern="^(PENDING|CONFIRMED|IN_PROGRESS|COMPLETED|CANCELLED|NO_SHOW)$"
    ),
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can access their appointments"
        )

    if not has_permission(current_user["role"], "appointments:read:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view your appointments"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    hospital_id = patient["hospital_id"]

    query = {
        "patient_id": patient["_id"],
        "hospital_id": hospital_id
    }

    if appointment_status:
        query["status"] = appointment_status

    skip = (page - 1) * limit

    total = await appointments_collection.count_documents(query)

    cursor = appointments_collection.find(query).sort(
        [("scheduled_at", -1), ("_id", -1)]
    ).skip(skip).limit(limit)

    appointments = await cursor.to_list(length=limit)

    doctor_ids = list({
        appointment["doctor_id"]
        for appointment in appointments
        if appointment.get("doctor_id")
    })

    department_ids = list({
        appointment["department_id"]
        for appointment in appointments
        if appointment.get("department_id")
    })

    doctors = await users_collection.find(
        {
            "_id": {"$in": doctor_ids},
            "hospital_id": hospital_id
        },
        {
            "full_name": 1
        }
    ).to_list(length=len(doctor_ids))

    departments = await departments_collection.find(
        {
            "_id": {"$in": department_ids},
            "hospital_id": hospital_id
        },
        {
            "name": 1
        }
    ).to_list(length=len(department_ids))

    doctor_names = {
        doctor["_id"]: doctor.get("full_name", "Doctor unavailable")
        for doctor in doctors
    }

    department_names = {
        department["_id"]: department.get("name", "Department unavailable")
        for department in departments
    }

    enriched_appointments = []

    for appointment in appointments:
        appointment_data = serialize_mongo_value(appointment)

        appointment_data["doctor_name"] = doctor_names.get(
            appointment.get("doctor_id"),
            "Doctor unavailable"
        )

        appointment_data["department_name"] = department_names.get(
            appointment.get("department_id"),
            "Department unavailable"
        )

        enriched_appointments.append(appointment_data)

    return {
        "appointments": enriched_appointments,
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": (total + limit - 1) // limit
    }


@router.get("/departments")
async def get_patient_departments(
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can view departments for appointment booking"
        )

    if not has_permission(current_user["role"], "appointments:book:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view departments"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    departments = await departments_collection.find({
        "hospital_id": patient["hospital_id"],
        "status": "active"
    }).sort("name", 1).to_list(length=100)

    return [
        {
            "id": str(department["_id"]),
            "name": department["name"]
        }
        for department in departments
    ]


@router.get("/doctors")
async def get_available_doctors(
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can view available doctors"
        )

    if not has_permission(current_user["role"], "appointments:book:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view doctors"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    doctors = await users_collection.find(
        {
            "hospital_id": patient["hospital_id"],
            "role": "doctor",
            "account_status": "active"
        },
        {
            "full_name": 1,
            "email": 1,
            "phone_number": 1
        }
    ).sort("full_name", 1).to_list(length=100)

    return {
        "doctors": [
            {
                "doctor_id": str(doctor["_id"]),
                "full_name": doctor["full_name"],
                "email": doctor["email"],
                "phone_number": doctor.get("phone_number")
            }
            for doctor in doctors
        ],
        "total": len(doctors)
    }
    
@router.patch("/my-appointments/{appointment_id}/cancel")
async def cancel_own_appointment(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can cancel their own appointments"
        )

    if not has_permission(current_user["role"], "appointments:manage:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to cancel appointments"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    hospital_id = patient["hospital_id"]
    appointment_object_id = get_object_id(appointment_id, "appointment ID")
    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": appointment_object_id,
                    "patient_id": patient["_id"],
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] == "CANCELLED":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment is already cancelled"
                )

            if appointment["status"] not in ["PENDING", "CONFIRMED"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only pending or confirmed appointments can be cancelled"
                )

            result = await appointments_collection.update_one(
                {
                    "_id": appointment_object_id,
                    "patient_id": patient["_id"],
                    "hospital_id": hospital_id,
                    "status": appointment["status"]
                },
                {
                    "$set": {
                        "status": "CANCELLED",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be cancelled"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="CANCEL",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "cancellation_type": "patient_self_cancellation",
                    "previous_status": appointment["status"]
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    cancelled_appointment = await appointments_collection.find_one({
        "_id": appointment_object_id,
        "patient_id": patient["_id"],
        "hospital_id": hospital_id
    })

    await notify_appointment_participants(
        cancelled_appointment,
        "appointment_cancelled",
        "Appointment Cancelled",
        "The patient has cancelled the appointment.",
        "cancelled"
    )

    return {
        "message": "Appointment cancelled successfully",
        "appointment": cancelled_appointment
    }

@router.patch("/my-appointments/{appointment_id}/reschedule")
async def reschedule_own_appointment(
    appointment_id: str,
    appointment_data: PatientAppointmentReschedule,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can reschedule their own appointments"
        )

    if not has_permission(current_user["role"], "appointments:manage:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to reschedule appointments"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient record not found"
        )

    hospital_id = patient["hospital_id"]
    appointment_object_id = get_object_id(appointment_id, "appointment ID")
    new_scheduled_at = ensure_aware_datetime(appointment_data.scheduled_at, "New appointment start")
    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": appointment_object_id,
                    "patient_id": patient["_id"],
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] not in ["PENDING", "CONFIRMED"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only scheduled or confirmed appointments can be rescheduled"
                )

            existing_scheduled_at = appointment["scheduled_at"]

            if existing_scheduled_at.tzinfo is None or existing_scheduled_at.utcoffset() is None:
                existing_scheduled_at = existing_scheduled_at.replace(tzinfo=timezone.utc)

            if existing_scheduled_at <= now:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Past or ongoing appointments cannot be rescheduled"
                )

            duration_minutes = appointment["duration_minutes"]
            new_ends_at = new_scheduled_at + timedelta(
                minutes=duration_minutes
            )
            await validate_doctor_working_hours(
                doctor_id=appointment["doctor_id"],
                hospital_id=hospital_id,
                scheduled_at=new_scheduled_at,
                ends_at=new_ends_at,
                session=session
            )
            
            lock_result = await doctor_availability_collection.update_one(
                {
                    "doctor_id": appointment["doctor_id"],
                    "hospital_id": hospital_id
                },
                {
                    "$inc": {"booking_version": 1}
                },
                session=session
            )

            if lock_result.modified_count != 1:
                raise HTTPException(
                    status_code=409,
                    detail="Could not secure the doctor's booking schedule. Please retry."
                )

            conflict = await appointments_collection.find_one(
                {
                    "hospital_id": hospital_id,
                    "doctor_id": appointment["doctor_id"],
                    "_id": {"$ne": appointment_object_id},
                    "status": {"$nin": ["CANCELLED", "NO_SHOW"]},
                    "scheduled_at": {"$lt": new_ends_at},
                    "ends_at": {"$gt": new_scheduled_at}
                },
                session=session
            )

            if conflict:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Doctor already has an appointment during this time"
                )

            result = await appointments_collection.update_one(
                {
                    "_id": appointment_object_id,
                    "patient_id": patient["_id"],
                    "hospital_id": hospital_id,
                    "status": appointment["status"],
                    "scheduled_at": appointment["scheduled_at"]
                },
                {
                    "$set": {
                        "scheduled_at": new_scheduled_at,
                        "ends_at": new_ends_at,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be rescheduled"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="RESCHEDULE",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_scheduled_at": appointment["scheduled_at"].isoformat(),
                    "new_scheduled_at": new_scheduled_at.isoformat()
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    updated_appointment = await appointments_collection.find_one({
        "_id": appointment_object_id,
        "patient_id": patient["_id"],
        "hospital_id": hospital_id
    })

    await notify_appointment_participants(
        updated_appointment,
        "appointment_rescheduled",
        "Appointment Rescheduled",
        "The appointment has been rescheduled by the patient.",
        f"rescheduled:{updated_appointment['updated_at'].isoformat()}"
    )

    return {
        "message": "Appointment rescheduled successfully",
        "appointment": updated_appointment
    }
    

@router.patch("/{appointment_id}/start")
async def start_appointment(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors can start appointments"
        )

    if not has_permission(
        current_user["role"],
        "appointments:complete:own"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to start appointments"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    appointment_object_id = ObjectId(appointment_id)
    now = datetime.now(timezone.utc)

    async with client.start_session() as session:

        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": appointment_object_id,
                    "hospital_id": hospital_id,
                    "doctor_id": current_user["_id"]
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found in your schedule"
                )

            if appointment["status"] != "CONFIRMED":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only confirmed appointments can be started"
                )

            if appointment["scheduled_at"] > now:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment cannot start before its scheduled time"
                )

            encounter_type = (
                "emergency"
                if appointment.get("appointment_type") == "EMERGENCY"
                else "OPD"
            )

            existing_encounter = await encounters_collection.find_one(
                {
                    "appointment_id": appointment_object_id,
                    "hospital_id": hospital_id
                },
                session=session
            )

            if existing_encounter:

                if (
                    existing_encounter["patient_id"] != appointment["patient_id"]
                    or existing_encounter["doctor_id"] != current_user["_id"]
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Existing encounter does not match this appointment"
                    )

                if existing_encounter["status"] != "open":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Existing encounter is not open"
                    )

                encounter_id = existing_encounter["_id"]

            else:

                encounter_document = {
                    "hospital_id": hospital_id,
                    "patient_id": appointment["patient_id"],
                    "doctor_id": current_user["_id"],
                    "appointment_id": appointment_object_id,
                    "encounter_type": encounter_type,
                    "chief_complaint": (
                        appointment.get("reason")
                        or "General consultation"
                    ),
                    "symptoms": [],
                    "clinical_notes": None,
                    "diagnosis": [],
                    "diagnosis_details": [],
                    "treatment_plan": None,
                    "allergies": [],
                    "vaccination_history": [],
                    "family_history": [],
                    "status": "open",
                    "created_at": now,
                    "updated_at": now
                }

                encounter_result = await encounters_collection.insert_one(
                    encounter_document,
                    session=session
                )

                encounter_id = encounter_result.inserted_id

                await create_audit_log(
                    user_id=str(current_user["_id"]),
                    action="encounter_created",
                    resource_type="encounter",
                    resource_id=str(encounter_id),
                    request=request,
                    details={
                        "patient_id": str(appointment["patient_id"]),
                        "appointment_id": appointment_id,
                        "encounter_type": encounter_type
                    },
                    session=session
                )

            # Change appointment status and link the encounter.
            result = await appointments_collection.update_one(
                {
                    "_id": appointment_object_id,
                    "hospital_id": hospital_id,
                    "doctor_id": current_user["_id"],
                    "status": "CONFIRMED"
                },
                {
                    "$set": {
                        "status": "IN_PROGRESS",
                        "encounter_id": encounter_id,
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be started"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="START",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_status": "CONFIRMED",
                    "new_status": "IN_PROGRESS",
                    "encounter_id": str(encounter_id)
                },
                session=session
            )

            return str(encounter_id)

        encounter_id = await session.with_transaction(
            transaction_callback
        )

    updated_appointment = await appointments_collection.find_one(
        {
            "_id": appointment_object_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }
    )

    return {
        "message": "Appointment started and EMR encounter created successfully",
        "appointment": updated_appointment,
        "encounter_id": encounter_id
    }



@router.patch("/{appointment_id}/complete")
async def complete_appointment(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors can complete appointments"
        )

    if not has_permission(current_user["role"], "appointments:complete:own"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to complete appointments"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": ObjectId(appointment_id),
                    "hospital_id": hospital_id,
                    "doctor_id": current_user["_id"]
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found in your schedule"
                )

            if appointment["status"] != "IN_PROGRESS":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only appointments in progress can be completed"
                )

            result = await appointments_collection.update_one(
                {
                    "_id": appointment["_id"],
                    "hospital_id": hospital_id,
                    "doctor_id": current_user["_id"],
                    "status": "IN_PROGRESS"
                },
                {
                    "$set": {
                        "status": "COMPLETED",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be completed"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="COMPLETE",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_status": appointment["status"]
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    updated_appointment = await appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "hospital_id": hospital_id}
    )

    return {
        "message": "Appointment completed successfully",
        "appointment": updated_appointment
    }

@router.patch("/{appointment_id}/confirm")
async def confirm_appointment(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to confirm appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):

            appointment = await appointments_collection.find_one(
                {
                    "_id": ObjectId(appointment_id),
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] != "PENDING":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only scheduled appointments can be confirmed"
                )

            result = await appointments_collection.update_one(
                {
                    "_id": appointment["_id"],
                    "hospital_id": hospital_id,
                    "status": "PENDING"
                },
                {
                    "$set": {
                        "status": "CONFIRMED",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be confirmed"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="CONFIRM",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_status": "PENDING"
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    updated_appointment = await appointments_collection.find_one(
        {
            "_id": ObjectId(appointment_id),
            "hospital_id": hospital_id
        }
    )

    return {
        "message": "Appointment confirmed successfully",
        "appointment": updated_appointment
    }
           


@router.patch("/{appointment_id}/no-show")
async def mark_appointment_no_show(
    appointment_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to manage appointments"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    now = datetime.now(timezone.utc)

    async with client.start_session() as session:
        async def transaction_callback(session):
            appointment = await appointments_collection.find_one(
                {
                    "_id": ObjectId(appointment_id),
                    "hospital_id": hospital_id
                },
                session=session
            )

            if appointment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found"
                )

            if appointment["status"] != "CONFIRMED":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only confirmed appointments can be marked as no-show"
                )

            if appointment["ends_at"] > now:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="An appointment cannot be marked as no-show before its scheduled end time"
                )

            result = await appointments_collection.update_one(
                {
                    "_id": appointment["_id"],
                    "hospital_id": hospital_id,
                    "status": "CONFIRMED"
                },
                {
                    "$set": {
                        "status": "NO_SHOW",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment could not be marked as no-show"
                )

            await create_audit_log(
                user_id=str(current_user["_id"]),
                action="NO_SHOW",
                resource="appointment",
                resource_id=appointment_id,
                request=request,
                details={
                    "previous_status": "CONFIRMED",
                    "new_status": "NO_SHOW"
                },
                session=session
            )

        await session.with_transaction(transaction_callback)
    updated_appointment = await appointments_collection.find_one(
        {
            "_id": ObjectId(appointment_id),
            "hospital_id": hospital_id
        }
    )

    return {
        "message": "Appointment marked as no-show",
        "appointment": updated_appointment
    }

@router.get("/{appointment_id}")
async def get_appointment_by_id(
    appointment_id: str,
    current_user: dict = Depends(get_current_user)
):
    user_role = current_user.get("role", "patient")

    if not has_permission(user_role, "appointments:manage"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this appointment"
        )

    hospital_id = current_user.get("hospital_id")

    if hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a hospital"
        )

    if not ObjectId.is_valid(appointment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment ID"
        )

    appointment = await appointments_collection.find_one({
        "_id": ObjectId(appointment_id),
        "hospital_id": hospital_id
    })

    if appointment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    return {
        "appointment": appointment
    }

@router.get("/doctors/{doctor_id}/availability")
async def get_doctor_availability(
    doctor_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patients can view doctor availability"
        )

    if not has_permission(current_user["role"], "appointments:book:own"):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view doctor availability"
        )

    if not ObjectId.is_valid(doctor_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid doctor ID"
        )

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient record not found"
        )

    doctor = await users_collection.find_one({
        "_id": ObjectId(doctor_id),
        "hospital_id": patient["hospital_id"],
        "role": "doctor",
        "account_status": "active"
    })

    if doctor is None:
        raise HTTPException(
            status_code=404,
            detail="Active doctor not found in your hospital"
        )

    availability = await doctor_availability_collection.find_one({
        "doctor_id": doctor["_id"],
        "hospital_id": patient["hospital_id"]
    })

    if availability is None:
        raise HTTPException(
            status_code=404,
            detail="Doctor has not configured availability"
        )

    return {
        "doctor_id": str(doctor["_id"]),
        "doctor_name": doctor["full_name"],
        "timezone": availability["timezone"],
        "weekly_schedule": availability["weekly_schedule"]
    }
     