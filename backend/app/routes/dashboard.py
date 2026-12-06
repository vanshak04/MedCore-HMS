from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.database import (
    hospitals_collection,
    users_collection,
    patients_collection,
    doctor_profiles_collection,
    departments_collection,
    appointments_collection,
    encounters_collection,
    prescriptions_collection,
    lab_orders_collection,
    radiology_orders_collection,
    invoices_collection,
    payments_collection,
    medicines_collection,
    medicine_batches_collection,
    vitals_collection
)
from app.core.security import get_current_user
from app.core.permissions import has_permission


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


STAFF_ROLES = [
    "hospital_admin",
    "doctor",
    "nurse",
    "receptionist",
    "lab_technician",
    "pharmacist",
    "accountant",
    "radiology_technician",
    "radiologist"
]


def get_date_range(
    start_date: datetime | None,
    end_date: datetime | None
):
    now = datetime.now(timezone.utc)

    if start_date is None:
        start_date = now.replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0
        )

    if end_date is None:
        end_date = now

    if start_date.tzinfo is None or start_date.utcoffset() is None:
        raise HTTPException(400, "Start date must include a timezone")

    if end_date.tzinfo is None or end_date.utcoffset() is None:
        raise HTTPException(400, "End date must include a timezone")

    if start_date > end_date:
        raise HTTPException(400, "Start date cannot be after end date")

    return start_date, end_date


def require_role(current_user: dict, role: str, permission: str | None = None):
    if current_user.get("role") != role:
        raise HTTPException(403, f"{role.replace('_', ' ').title()} access required")

    if permission and not has_permission(role, permission):
        raise HTTPException(403, "Permission denied")


def get_hospital_id(current_user: dict):
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(400, "Hospital not assigned")

    return hospital_id


async def count(collection, query):
    return await collection.count_documents(query)


async def sum_field(collection, query, field):
    pipeline = [
        {"$match": query},
        {
            "$group": {
                "_id": None,
                "total": {"$sum": f"${field}"}
            }
        }
    ]

    cursor = await collection.aggregate(pipeline)
    result = await cursor.to_list(length=1)

    return result[0]["total"] if result else 0


async def get_appointment_metrics(base_query, start_date, end_date):
    date_query = {
        **base_query,
        "scheduled_at": {
            "$gte": start_date,
            "$lte": end_date
        }
    }

    statuses = [
        "PENDING",
        "CONFIRMED",
        "IN_PROGRESS",
        "COMPLETED",
        "CANCELLED",
        "NO_SHOW"
    ]

    metrics = {
        "total": await count(appointments_collection, date_query)
    }

    for appointment_status in statuses:
        metrics[appointment_status.lower()] = await count(
            appointments_collection,
            {
                **date_query,
                "status": appointment_status
            }
        )

    return metrics


async def get_status_metrics(
    collection,
    base_query,
    statuses,
    start_date,
    end_date,
    date_field="created_at"
):
    date_query = {
        **base_query,
        date_field: {
            "$gte": start_date,
            "$lte": end_date
        }
    }

    metrics = {
        "total": await count(collection, date_query)
    }

    for item_status in statuses:
        metrics[item_status] = await count(
            collection,
            {
                **date_query,
                "status": item_status
            }
        )

    return metrics


@router.get("/global")
async def global_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "super_admin",
        "analytics:global:read"
    )

    start_date, end_date = get_date_range(start_date, end_date)

    period = {
        "$gte": start_date,
        "$lte": end_date
    }

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "hospitals": {
            "total": await count(hospitals_collection, {}),
            "active": await count(
                hospitals_collection,
                {"status": "active"}
            ),
            "pending": await count(
                hospitals_collection,
                {"status": "pending"}
            ),
            "inactive": await count(
                hospitals_collection,
                {"status": "inactive"}
            ),
            "suspended": await count(
                hospitals_collection,
                {"status": "suspended"}
            ),
            "created_in_period": await count(
                hospitals_collection,
                {"created_at": period}
            )
        },
        "users": {
            "total": await count(users_collection, {}),
            "active": await count(
                users_collection,
                {"account_status": "active"}
            ),
            "created_in_period": await count(
                users_collection,
                {"created_at": period}
            )
        },
        "patients": {
            "total": await count(
                patients_collection,
                {"is_deleted": False}
            ),
            "assigned_patients_created_in_period": await count(
                patients_collection,
                {
                    "is_deleted": False,
                    "created_at": period
                }
            )
        },
        "appointments": {
            "total_in_period": await count(
                appointments_collection,
                {"scheduled_at": period}
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/hospital")
async def hospital_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "hospital_admin",
        "analytics:hospital:read"
    )

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    hospital_query = {"hospital_id": hospital_id}

    active_patients_query = {
        **hospital_query,
        "is_deleted": False
    }

    active_users_query = {
        **hospital_query,
        "account_status": "active"
    }

    period = {
        "$gte": start_date,
        "$lte": end_date
    }

    appointment_metrics = await get_appointment_metrics(
        hospital_query,
        start_date,
        end_date
    )

    encounter_period_query = {
        **hospital_query,
        "created_at": period
    }

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "patients": {
            "total": await count(
                patients_collection,
                active_patients_query
            ),
            "registered_in_period": await count(
                patients_collection,
                {
                    **active_patients_query,
                    "created_at": period
                }
            )
        },
        "staff": {
            "total": await count(
                users_collection,
                {
                    **active_users_query,
                    "role": {"$in": STAFF_ROLES}
                }
            ),
            "doctors": await count(
                users_collection,
                {
                    **active_users_query,
                    "role": "doctor"
                }
            ),
            "departments": await count(
                departments_collection,
                {
                    **hospital_query,
                    "status": "active"
                }
            )
        },
        "appointments": appointment_metrics,
        "encounters": {
            "created_in_period": await count(
                encounters_collection,
                encounter_period_query
            ),
            "open_current": await count(
                encounters_collection,
                {
                    **hospital_query,
                    "status": "open"
                }
            ),
            "completed_in_period": await count(
                encounters_collection,
                {
                    **hospital_query,
                    "status": "completed",
                    "completed_at": period
                }
            ),
            "cancelled_in_period": await count(
                encounters_collection,
                {
                    **encounter_period_query,
                    "status": "cancelled"
                }
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/doctor")
async def doctor_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(current_user, "doctor", "encounters:read")

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    doctor_query = {
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"]
    }

    period = {
        "$gte": start_date,
        "$lte": end_date
    }

    appointment_metrics = await get_appointment_metrics(
        doctor_query,
        start_date,
        end_date
    )

    encounter_period_query = {
        **doctor_query,
        "created_at": period
    }

    prescription_statuses = [
        "pending",
        "verified",
        "partially_dispensed",
        "dispensed",
        "cancelled"
    ]

    lab_statuses = [
        "pending",
        "in_progress",
        "completed",
        "approved",
        "cancelled"
    ]

    prescription_activity = await get_status_metrics(
        prescriptions_collection,
        doctor_query,
        prescription_statuses,
        start_date,
        end_date
    )

    lab_activity = await get_status_metrics(
        lab_orders_collection,
        doctor_query,
        lab_statuses,
        start_date,
        end_date
    )

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "appointments": appointment_metrics,
        "encounters": {
            "created_in_period": await count(
                encounters_collection,
                encounter_period_query
            ),
            "open_current": await count(
                encounters_collection,
                {
                    **doctor_query,
                    "status": "open"
                }
            ),
            "completed_in_period": await count(
                encounters_collection,
                {
                    **doctor_query,
                    "status": "completed",
                    "completed_at": period
                }
            )
        },
        "prescriptions": {
            "activity_in_period": prescription_activity,
            "pending_current": await count(
                prescriptions_collection,
                {
                    **doctor_query,
                    "status": "pending"
                }
            )
        },
        "lab_orders": {
            "activity_in_period": lab_activity,
            "pending_current": await count(
                lab_orders_collection,
                {
                    **doctor_query,
                    "status": {"$in": ["pending", "in_progress"]}
                }
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/receptionist")
async def receptionist_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "receptionist",
        "patients:read"
    )

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    hospital_query = {"hospital_id": hospital_id}

    active_patients_query = {
        **hospital_query,
        "is_deleted": False
    }

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "patients": {
            "total": await count(
                patients_collection,
                active_patients_query
            ),
            "registered_in_period": await count(
                patients_collection,
                {
                    **active_patients_query,
                    "created_at": {
                        "$gte": start_date,
                        "$lte": end_date
                    }
                }
            )
        },
        "appointments": await get_appointment_metrics(
            hospital_query,
            start_date,
            end_date
        ),
        "generated_at": datetime.now(timezone.utc)
    }

@router.get("/nurse")
async def nurse_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "nurse",
        "patients:read:assigned"
    )

    hospital_id = get_hospital_id(current_user)
    start_date, end_date = get_date_range(start_date, end_date)

    nurse_id = current_user["_id"]

    assigned_patients_query = {
        "hospital_id": hospital_id,
        "assigned_staff_ids": nurse_id,
        "is_deleted": False
    }

    assigned_patients = await patients_collection.find(
        assigned_patients_query,
        {"_id": 1}
    ).to_list(length=None)

    patient_ids = [patient["_id"] for patient in assigned_patients]

    period = {
        "$gte": start_date,
        "$lte": end_date
    }

    patient_query = {
        "hospital_id": hospital_id,
        "patient_id": {"$in": patient_ids}
    }

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "patients": {
            "assigned_total": len(patient_ids),
            "registered_in_period": await count(
                patients_collection,
                {
                    **assigned_patients_query,
                    "created_at": period
                }
            )
        },
        "vitals": {
            "recorded_in_period": await count(
                vitals_collection,
                {
                    **patient_query,
                    "created_at": period
                }
            )
        },
        "encounters": {
            "open_current": await count(
                encounters_collection,
                {
                    **patient_query,
                    "status": "open"
                }
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }
    
@router.get("/patient")
async def patient_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "patient",
        "records:read:own"
    )

    start_date, end_date = get_date_range(start_date, end_date)

    patient = await patients_collection.find_one({
        "user_id": current_user["_id"],
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(404, "Patient profile not found")

    hospital_id = patient["hospital_id"]
    patient_id = patient["_id"]

    patient_query = {
        "hospital_id": hospital_id,
        "patient_id": patient_id
    }

    period = {
        "$gte": start_date,
        "$lte": end_date
    }

    now = datetime.now(timezone.utc)

    upcoming_appointments = await count(
        appointments_collection,
        {
            **patient_query,
            "scheduled_at": {"$gte": now},
            "status": {"$in": ["PENDING", "CONFIRMED"]}
        }
    )

    outstanding_invoice_query = {
        **patient_query,
        "status": {"$in": ["issued", "partially_paid"]}
    }

    outstanding_balance = await sum_field(
        invoices_collection,
        outstanding_invoice_query,
        "balance_due"
    )

    return {
        "patient": {
            "id": str(patient_id),
            "patient_number": patient["patient_number"],
            "full_name": patient["full_name"]
        },
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "appointments": {
            "upcoming": upcoming_appointments
        },
        "medical_records": {
            "total_encounters": await count(
                encounters_collection,
                patient_query
            ),
            "encounters_in_period": await count(
                encounters_collection,
                {
                    **patient_query,
                    "created_at": period
                }
            )
        },
        "prescriptions": {
            "active": await count(
                prescriptions_collection,
                {
                    **patient_query,
                    "status": {
                        "$in": [
                            "pending",
                            "verified",
                            "partially_dispensed"
                        ]
                    }
                }
            )
        },
        "lab_reports": {
            "approved": await count(
                lab_orders_collection,
                {
                    **patient_query,
                    "status": "approved"
                }
            )
        },
        "billing": {
            "outstanding_invoices": await count(
                invoices_collection,
                outstanding_invoice_query
            ),
            "outstanding_balance": round(
                outstanding_balance,
                2
            )
        },
        "payments": {
            "completed_in_period": await count(
                payments_collection,
                {
                    **patient_query,
                    "status": "completed",
                    "created_at": period
                }
            )
        },
        "generated_at": now
    }

@router.get("/pharmacy")
async def pharmacy_dashboard(
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "pharmacist",
        "inventory:manage"
    )

    hospital_id = get_hospital_id(current_user)

    today = datetime.now(timezone.utc).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )
    expiry_limit = today + timedelta(days=30)

    hospital_query = {"hospital_id": hospital_id}

    medicines = await medicines_collection.find(
        hospital_query
    ).to_list(length=None)

    eligible_stock_query = {
        **hospital_query,
        "status": "active",
        "expiry_date": {"$gt": today},
        "quantity": {"$gt": 0}
    }

    stock_pipeline = [
        {"$match": eligible_stock_query},
        {
            "$group": {
                "_id": "$medicine_id",
                "available_quantity": {"$sum": "$quantity"},
                "inventory_value": {
                    "$sum": {
                        "$multiply": ["$quantity", "$unit_cost"]
                    }
                }
            }
        }
    ]

    stock_cursor = await medicine_batches_collection.aggregate(
        stock_pipeline
    )

    stock_results = await stock_cursor.to_list(length=None)

    stock_by_medicine = {
        item["_id"]: item
        for item in stock_results
    }

    low_stock = []

    for medicine in medicines:
        stock = stock_by_medicine.get(medicine["_id"], {})
        quantity = stock.get("available_quantity", 0)

        if quantity <= medicine["reorder_level"]:
            low_stock.append({
                "medicine_id": str(medicine["_id"]),
                "medicine_name": medicine["medicine_name"],
                "available_quantity": quantity,
                "reorder_level": medicine["reorder_level"]
            })

    expiring_query = {
        **hospital_query,
        "status": "active",
        "quantity": {"$gt": 0},
        "expiry_date": {
            "$gt": today,
            "$lte": expiry_limit
        }
    }

    expired_query = {
        **hospital_query,
        "status": "active",
        "quantity": {"$gt": 0},
        "expiry_date": {"$lte": today}
    }

    inventory_value = sum(
        item.get("inventory_value", 0)
        for item in stock_results
    )

    return {
        "inventory": {
            "total_medicines": len(medicines),
            "total_batches": await count(
                medicine_batches_collection,
                hospital_query
            ),
            "available_units": sum(
                item.get("available_quantity", 0)
                for item in stock_results
            ),
            "inventory_value": round(inventory_value, 2)
        },
        "stock_alerts": {
            "low_stock_medicines": len(low_stock),
            "low_stock_items": low_stock
        },
        "expiry": {
            "expiring_within_30_days": await count(
                medicine_batches_collection,
                expiring_query
            ),
            "expired_batches": await count(
                medicine_batches_collection,
                expired_query
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/laboratory")
async def laboratory_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "lab_technician",
        "lab_orders:read"
    )

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    hospital_query = {"hospital_id": hospital_id}

    statuses = [
        "pending",
        "in_progress",
        "completed",
        "approved",
        "cancelled"
    ]

    activity = await get_status_metrics(
        lab_orders_collection,
        hospital_query,
        statuses,
        start_date,
        end_date
    )

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "orders": {
            "activity_in_period": activity,
            "pending_current": await count(
                lab_orders_collection,
                {
                    **hospital_query,
                    "status": "pending"
                }
            ),
            "in_progress_current": await count(
                lab_orders_collection,
                {
                    **hospital_query,
                    "status": "in_progress"
                }
            ),
            "awaiting_approval_current": await count(
                lab_orders_collection,
                {
                    **hospital_query,
                    "status": "completed"
                }
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/radiology")
async def radiology_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    role = current_user.get("role")

    if role not in {"radiology_technician", "radiologist"}:
        raise HTTPException(403, "Radiology access required")

    if not has_permission(role, "radiology_orders:read"):
        raise HTTPException(403, "Permission denied")

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    hospital_query = {"hospital_id": hospital_id}

    statuses = [
        "pending",
        "scheduled",
        "in_progress",
        "completed",
        "reported",
        "approved",
        "cancelled"
    ]

    activity = await get_status_metrics(
        radiology_orders_collection,
        hospital_query,
        statuses,
        start_date,
        end_date
    )

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "orders": {
            "activity_in_period": activity,
            "pending_current": await count(
                radiology_orders_collection,
                {
                    **hospital_query,
                    "status": "pending"
                }
            ),
            "in_progress_current": await count(
                radiology_orders_collection,
                {
                    **hospital_query,
                    "status": "in_progress"
                }
            ),
            "awaiting_report_current": await count(
                radiology_orders_collection,
                {
                    **hospital_query,
                    "status": "completed"
                }
            ),
            "awaiting_approval_current": await count(
                radiology_orders_collection,
                {
                    **hospital_query,
                    "status": "reported"
                }
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }


@router.get("/accounting")
async def accounting_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_role(
        current_user,
        "accountant",
        "financial_reports:read"
    )

    hospital_id = get_hospital_id(current_user)

    start_date, end_date = get_date_range(start_date, end_date)

    hospital_query = {"hospital_id": hospital_id}

    completed_payment_query = {
        **hospital_query,
        "status": "completed",
        "created_at": {
            "$gte": start_date,
            "$lte": end_date
        }
    }

    refunded_payment_query = {
        **hospital_query,
        "status": "refunded",
        "updated_at": {
            "$gte": start_date,
            "$lte": end_date
        }
    }

    outstanding_invoice_query = {
        **hospital_query,
        "status": {"$in": ["issued", "partially_paid"]}
    }

    invoice_statuses = [
        "draft",
        "issued",
        "partially_paid",
        "paid",
        "cancelled"
    ]

    invoice_activity = await get_status_metrics(
        invoices_collection,
        hospital_query,
        invoice_statuses,
        start_date,
        end_date
    )

    gross_collected = await sum_field(
        payments_collection,
        completed_payment_query,
        "amount"
    )

    outstanding_balance = await sum_field(
        invoices_collection,
        outstanding_invoice_query,
        "balance_due"
    )

    return {
        "period": {
            "start_date": start_date,
            "end_date": end_date
        },
        "payments": {
            "completed_count": await count(
                payments_collection,
                completed_payment_query
            ),
            "gross_collected": round(gross_collected, 2),
            "pending_count": await count(
                payments_collection,
                {
                    **hospital_query,
                    "status": "pending"
                }
            ),
            "failed_count": await count(
                payments_collection,
                {
                    **hospital_query,
                    "status": "failed",
                    "created_at": {
                        "$gte": start_date,
                        "$lte": end_date
                    }
                }
            )
        },
        "invoices": {
            "activity_in_period": invoice_activity,
            "outstanding_count": await count(
                invoices_collection,
                outstanding_invoice_query
            ),
            "outstanding_balance": round(
                outstanding_balance,
                2
            )
        },
        "generated_at": datetime.now(timezone.utc)
    }
