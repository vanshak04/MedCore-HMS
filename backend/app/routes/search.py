import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.database import (
    hospitals_collection,
    users_collection,
    patients_collection,
    appointments_collection,
    encounters_collection,
    prescriptions_collection,
    lab_orders_collection,
    radiology_orders_collection,
    invoices_collection,
    medicines_collection
)
from app.core.security import get_current_user
from app.core.permissions import has_permission


router = APIRouter(prefix="/search", tags=["Global Search"])


async def find_results(collection, query, projection, limit):
    cursor = collection.find(
        query,
        projection
    ).limit(limit)

    return await cursor.to_list(length=limit)


def make_search_query(fields, term):
    pattern = re.escape(term)

    return {
        "$or": [
            {
                field: {
                    "$regex": pattern,
                    "$options": "i"
                }
            }
            for field in fields
        ]
    }


def serialize_result(record, category, title, subtitle=None):
    return {
        "id": str(record.get("_id", "")),
        "type": category,
        "title": str(title or category.replace("_", " ").title()),
        "subtitle": str(subtitle) if subtitle is not None else None
    }


def format_datetime(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return "Date unavailable"


def format_status(record):
    return str(record.get("status") or "Status unavailable")


async def get_patient_ids_for_user(current_user, hospital_id):
    role = current_user["role"]
    user_id = current_user["_id"]

    if role in {"hospital_admin", "receptionist"}:
        return None

    if role == "doctor":
        encounters = await encounters_collection.find(
            {
                "hospital_id": hospital_id,
                "doctor_id": user_id
            },
            {"patient_id": 1}
        ).to_list(length=5000)

        appointments = await appointments_collection.find(
            {
                "hospital_id": hospital_id,
                "doctor_id": user_id
            },
            {"patient_id": 1}
        ).to_list(length=5000)

        return list({
            item["patient_id"]
            for item in encounters + appointments
            if item.get("patient_id")
        })

    if role == "nurse":
        patients = await patients_collection.find(
            {
                "hospital_id": hospital_id,
                "is_deleted": False,
                "assigned_staff_ids": user_id
            },
            {"_id": 1}
        ).to_list(length=5000)

        return [patient["_id"] for patient in patients]

    if role == "patient":
        patient = await patients_collection.find_one(
            {
                "hospital_id": hospital_id,
                "user_id": user_id,
                "is_deleted": False
            },
            {"_id": 1}
        )

        return [patient["_id"]] if patient else []

    return []

async def get_matching_patient_ids(hospital_id, patient_ids, term):
    query = {
        "hospital_id": hospital_id,
        "is_deleted": False,
        **make_search_query(
            ["full_name", "patient_number", "phone_number", "email"],
            term
        )
    }

    if patient_ids is not None:
        query["_id"] = {"$in": patient_ids}

    matching_patients = await find_results(
        patients_collection,
        query,
        {"_id": 1},
        100
    )

    return [patient["_id"] for patient in matching_patients]

@router.get("/")
async def global_search(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=10, ge=1, le=25),
    current_user: dict = Depends(get_current_user)
):
    role = current_user.get("role")
    hospital_id = current_user.get("hospital_id")

    term = q.strip()

    if len(term) < 2:
        raise HTTPException(
            status_code=400,
            detail="Search term must contain at least 2 characters"
        )

    results = {
        "patients": [],
        "staff": [],
        "appointments": [],
        "encounters": [],
        "prescriptions": [],
        "lab_orders": [],
        "radiology_orders": [],
        "invoices": [],
        "medicines": [],
        "hospitals": []
    }

    search_limit = limit

    if role == "super_admin":
        if not has_permission(role, "analytics:global:read"):
            raise HTTPException(403, "Permission denied")

        hospital_records = await find_results(
            hospitals_collection,
            make_search_query(
                ["name", "registration_number", "email"],
                term
            ),
            {
                "_id": 1,
                "name": 1,
                "registration_number": 1,
                "status": 1
            },
            search_limit
        )

        results["hospitals"] = [
            serialize_result(
                item,
                "hospital",
                item.get("name") or "Hospital",
                f'{item.get("registration_number") or "Registration unavailable"} · {format_status(item)}'
            )
            for item in hospital_records
        ]

        staff_records = await find_results(
            users_collection,
            {
                "account_status": "active",
                "role": {"$in": [
                    "hospital_admin",
                    "doctor",
                    "nurse",
                    "receptionist",
                    "lab_technician",
                    "pharmacist",
                    "accountant",
                    "radiology_technician",
                    "radiologist"
                ]},
                **make_search_query(
                    ["full_name", "email"],
                    term
                )
            },
            {
                "_id": 1,
                "full_name": 1,
                "email": 1,
                "role": 1,
                "hospital_id": 1
            },
            search_limit
        )

        results["staff"] = [
            serialize_result(
                item,
                "staff",
                item.get("full_name") or "Staff member",
                f'{(item.get("role") or "staff").replace("_", " ")} · {item.get("email", "")}'
            )
            for item in staff_records
        ]

        return {
            "query": term,
            "results": results,
            "generated_at": datetime.now(timezone.utc)
        }

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    hospital_query = {"hospital_id": hospital_id}

    patient_ids = await get_patient_ids_for_user(
        current_user,
        hospital_id
    )

    patient_role_permissions = {
        "hospital_admin": "patients:read",
        "receptionist": "patients:read",
        "doctor": "patients:read:assigned",
        "nurse": "patients:read:assigned"
    }

    patient_permission = patient_role_permissions.get(role)

    if patient_permission and has_permission(role, patient_permission):
        patient_query = {
            **hospital_query,
            "is_deleted": False,
            **make_search_query(
                [
                    "full_name",
                    "patient_number",
                    "phone_number",
                    "email"
                ],
                term
            )
        }

        if patient_ids is not None:
            patient_query["_id"] = {"$in": patient_ids}

        patient_records = await find_results(
            patients_collection,
            patient_query,
            {
                "_id": 1,
                "full_name": 1,
                "patient_number": 1,
                "phone_number": 1
            },
            search_limit
        )

        results["patients"] = [
            serialize_result(
                item,
                "patient",
                item.get("full_name") or "Staff member",
                f'{item.get("patient_number") or "Patient"} · {item.get("phone_number", "")}'
            )
            for item in patient_records
        ]

    if role in {"hospital_admin", "receptionist"}:
        if has_permission(role, "staff:manage"):
            staff_records = await find_results(
                users_collection,
                {
                    **hospital_query,
                    "account_status": "active",
                    "role": {"$ne": "patient"},
                    **make_search_query(
                        ["full_name", "email"],
                        term
                    )
                },
                {
                    "_id": 1,
                    "full_name": 1,
                    "email": 1,
                    "role": 1
                },
                search_limit
            )

            results["staff"] = [
                serialize_result(
                    item,
                    "staff",
                    item.get("full_name") or "Staff member",
                    f'{(item.get("role") or "staff").replace("_", " ")} · {item.get("email", "")}'
                )
                for item in staff_records
            ]

        if role == "hospital_admin" or has_permission(
            role,
            "appointments:manage"
        ):
            matching_patient_ids = await get_matching_patient_ids(
                hospital_id,
                patient_ids,
                term
            )

            appointment_records = await find_results(
                appointments_collection,
                {
                    **hospital_query,
                    "$or": [
                        {
                            "reason": {
                                "$regex": re.escape(term),
                                "$options": "i"
                            }
                        },
                        {
                            "patient_id": {
                                "$in": matching_patient_ids
                            }
                        }
                    ]
                },
                {
                    "_id": 1,
                    "patient_id": 1,
                    "doctor_id": 1,
                    "reason": 1,
                    "scheduled_at": 1,
                    "status": 1
                },
                search_limit
            )

            results["appointments"] = [
                serialize_result(
                    item,
                    "appointment",
                    item.get("reason") or "Appointment",
                    f'{format_status(item)} · {format_datetime(item.get("scheduled_at"))}'
                )
                for item in appointment_records
            ]

        if has_permission(role, "invoices:create"):
            invoice_query = {
                **hospital_query,
                **make_search_query(["invoice_number"], term)
            }

            if patient_ids is not None:
                invoice_query["patient_id"] = {"$in": patient_ids}

            invoice_records = await find_results(
                invoices_collection,
                invoice_query,
                {
                    "_id": 1,
                    "invoice_number": 1,
                    "total_amount": 1,
                    "status": 1
                },
                search_limit
            )

            results["invoices"] = [
                serialize_result(
                    item,
                    "invoice",
                    item.get("invoice_number") or "Invoice",
                    f'{format_status(item)} · ₹{item.get("total_amount", 0)}'
                )
                for item in invoice_records
            ]

    if role == "doctor":
        doctor_query = {
            **hospital_query,
            "doctor_id": current_user["_id"]
        }

        appointment_records = await find_results(
            appointments_collection,
            {
                **doctor_query,
                "$or": [
                    {
                        "reason": {
                            "$regex": re.escape(term),
                            "$options": "i"
                        }
                    },
                    {
                        "patient_id": {"$in": patient_ids or []}
                    }
                ]
            },
            {
                "_id": 1,
                "reason": 1,
                "scheduled_at": 1,
                "status": 1
            },
            search_limit
        )

        results["appointments"] = [
            serialize_result(
                item,
                "appointment",
                item.get("reason") or "Appointment",
                f'{format_status(item)} · {format_datetime(item.get("scheduled_at"))}'
            )
            for item in appointment_records
        ]

        encounter_records = await find_results(
            encounters_collection,
            {
                **doctor_query,
                "patient_id": {"$in": patient_ids or []},
                **make_search_query(
                    ["chief_complaint", "diagnosis", "clinical_notes"],
                    term
                )
            },
            {
                "_id": 1,
                "chief_complaint": 1,
                "diagnosis": 1,
                "status": 1
            },
            search_limit
        )

        results["encounters"] = [
            serialize_result(
                item,
                "encounter",
                item.get("diagnosis") or item.get("chief_complaint") or "Encounter",
                format_status(item)
            )
            for item in encounter_records
        ]

        prescription_records = await find_results(
            prescriptions_collection,
            {
                **doctor_query,
                "patient_id": {"$in": patient_ids or []},
                "medicines.medicine_name": {
                    "$regex": re.escape(term),
                    "$options": "i"
                }
            },
            {
                "_id": 1,
                "status": 1,
                "created_at": 1
            },
            search_limit
        )

        results["prescriptions"] = [
            serialize_result(
                item,
                "prescription",
                "Prescription",
                format_status(item)
            )
            for item in prescription_records
        ]

    if role == "nurse":
        matching_patient_ids = await get_matching_patient_ids(
            hospital_id,
            patient_ids,
            term
        )

        appointment_records = await find_results(
            appointments_collection,
            {
                **hospital_query,
                "patient_id": {"$in": patient_ids or []},
                "$or": [
                    {
                        "reason": {
                            "$regex": re.escape(term),
                            "$options": "i"
                        }
                    },
                    {
                        "patient_id": {
                            "$in": matching_patient_ids or []
                        }
                    }
                ]
            },
            {
                "_id": 1,
                "patient_id": 1,
                "reason": 1,
                "scheduled_at": 1,
                "status": 1
            },
            search_limit
        )

        results["appointments"] = [
            serialize_result(
                item,
                "appointment",
                item.get("reason") or "Appointment",
                f'{format_status(item)} · {format_datetime(item.get("scheduled_at"))}'
            )
            for item in appointment_records
        ]

    if role == "patient":
        if not patient_ids:
            return {
                "query": term,
                "results": results,
                "generated_at": datetime.now(timezone.utc)
            }

        if not has_permission(role, "appointments:read:own"):
            raise HTTPException(403, "Permission denied")

        patient_id = patient_ids[0]
        patient_query = {
            **hospital_query,
            "patient_id": patient_id
        }

        if has_permission(role, "records:read:own"):
            encounter_records = await find_results(
                encounters_collection,
                {
                    **patient_query,
                    **make_search_query(
                        ["chief_complaint", "diagnosis", "clinical_notes"],
                        term
                    )
                },
                {"_id": 1, "chief_complaint": 1, "diagnosis": 1, "status": 1},
                search_limit
            )

            results["encounters"] = [
                serialize_result(
                    item,
                    "encounter",
                    item.get("diagnosis") or item.get("chief_complaint") or "Medical record",
                    format_status(item)
                )
                for item in encounter_records
            ]

            prescription_records = await find_results(
                prescriptions_collection,
                {
                    **patient_query,
                    "status": {"$ne": "cancelled"},
                    "medicines.medicine_name": {
                        "$regex": re.escape(term),
                        "$options": "i"
                    }
                },
                {"_id": 1, "status": 1, "created_at": 1},
                search_limit
            )

            results["prescriptions"] = [
                serialize_result(
                    item,
                    "prescription",
                    "Prescription",
                    format_status(item)
                )
                for item in prescription_records
            ]

            lab_records = await find_results(
                lab_orders_collection,
                {
                    **patient_query,
                    "status": "approved",
                    **make_search_query(["tests.test_name", "clinical_notes"], term)
                },
                {"_id": 1, "tests": 1, "status": 1, "updated_at": 1},
                search_limit
            )

            results["lab_orders"] = [
                serialize_result(
                    item,
                    "lab_order",
                    ", ".join(
                        test.get("test_name", "Lab test")
                        for test in item.get("tests", [])
                    ) or "Lab report",
                    format_status(item)
                )
                for item in lab_records
            ]

        invoice_records = await find_results(
            invoices_collection,
            {
                **patient_query,
                "status": {"$in": ["issued", "partially_paid", "paid"]},
                **make_search_query(["invoice_number"], term)
            },
            {"_id": 1, "invoice_number": 1, "total_amount": 1, "status": 1},
            search_limit
        )

        results["invoices"] = [
            serialize_result(
                item,
                "invoice",
                item.get("invoice_number") or "Invoice",
                f'{format_status(item)} · ₹{item.get("total_amount", 0)}'
            )
            for item in invoice_records
        ]

        appointment_records = await find_results(
            appointments_collection,
            {
                **patient_query,
                **make_search_query(["reason"], term)
            },
            {"_id": 1, "reason": 1, "scheduled_at": 1, "status": 1},
            search_limit
        )

        results["appointments"] = [
            serialize_result(
                item,
                "appointment",
                item.get("reason") or "Appointment",
                f'{format_status(item)} · {format_datetime(item.get("scheduled_at"))}'
            )
            for item in appointment_records
        ]

    if role == "pharmacist":
        if has_permission(role, "inventory:manage"):
            medicine_records = await find_results(
                medicines_collection,
                {
                    **hospital_query,
                    **make_search_query(
                        ["medicine_name", "generic_name"],
                        term
                    )
                },
                {
                    "_id": 1,
                    "medicine_name": 1,
                    "generic_name": 1,
                    "form": 1
                },
                search_limit
            )

            results["medicines"] = [
                serialize_result(
                    item,
                    "medicine",
                    item.get("medicine_name") or "Medicine",
                    f'{item.get("generic_name") or ""} · {item.get("form") or ""}'
                )
                for item in medicine_records
            ]

        if has_permission(role, "prescriptions:verify"):
            prescription_records = await find_results(
                prescriptions_collection,
                {
                    **hospital_query,
                    **make_search_query(
                        ["medicines.medicine_name"],
                        term
                    )
                },
                {
                    "_id": 1,
                    "status": 1,
                    "created_at": 1
                },
                search_limit
            )

            results["prescriptions"] = [
                serialize_result(
                    item,
                    "prescription",
                    "Prescription",
                    format_status(item)
                )
                for item in prescription_records
            ]

    if role == "lab_technician":
        if has_permission(role, "lab_orders:read"):
            lab_records = await find_results(
                lab_orders_collection,
                {
                    **hospital_query,
                    **make_search_query(
                        ["tests.test_name", "clinical_notes"],
                        term
                    )
                },
                {
                    "_id": 1,
                    "tests": 1,
                    "status": 1,
                    "priority": 1,
                    "created_at": 1
                },
                search_limit
            )

            results["lab_orders"] = [
                serialize_result(
                    item,
                    "lab_order",
                    ", ".join(
                        test.get("test_name", "Lab test")
                        for test in item.get("tests", [])
                    ) or "Lab order",
                    f'{format_status(item)} · {item.get("priority") or "Normal"}'
                )
                for item in lab_records
            ]

    if role in {"radiology_technician", "radiologist"}:
        if has_permission(role, "radiology_orders:read"):
            radiology_records = await find_results(
                radiology_orders_collection,
                {
                    **hospital_query,
                    **make_search_query(
                        [
                            "imaging_type",
                            "body_part",
                            "clinical_indication",
                            "report.findings",
                            "report.impression",
                            "report.recommendations"
                        ],
                        term
                    )
                },
                {
                    "_id": 1,
                    "imaging_type": 1,
                    "body_part": 1,
                    "status": 1,
                    "priority": 1
                },
                search_limit
            )

            results["radiology_orders"] = [
                serialize_result(
                    item,
                    "radiology_order",
                    f'{item.get("imaging_type") or "Imaging"} · {item.get("body_part") or "Body part unavailable"}',
                    f'{format_status(item)} · {item.get("priority") or "Normal"}'
                )
                for item in radiology_records
            ]

    if role == "accountant":
        if has_permission(role, "financial_reports:read"):
            invoice_records = await find_results(
                invoices_collection,
                {
                    **hospital_query,
                    **make_search_query(
                        ["invoice_number"],
                        term
                    )
                },
                {
                    "_id": 1,
                    "invoice_number": 1,
                    "total_amount": 1,
                    "status": 1
                },
                search_limit
            )

            results["invoices"] = [
                serialize_result(
                    item,
                    "invoice",
                    item.get("invoice_number") or "Invoice",
                    f'{format_status(item)} · ₹{item.get("total_amount", 0)}'
                )
                for item in invoice_records
            ]

    return {
        "query": term,
        "results": results,
        "generated_at": datetime.now(timezone.utc)
    }
