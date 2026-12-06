import asyncio
from pymongo import AsyncMongoClient
from app.core.config import MONGODB_URI
from contextlib import asynccontextmanager
from datetime import timezone

client = AsyncMongoClient(
    MONGODB_URI, 
    tz_aware=True, 
    tzinfo=timezone.utc)

db = client["medcore"]

users_collection = db["users"]

hospitals_collection = db["hospitals"]

departments_collection = db["departments"]

doctor_profiles_collection = db["doctor_profiles"]

patients_collection = db["patients"]

appointments_collection = db["appointments"]

doctor_availability_collection = db["doctor_availability"]

encounters_collection = db["encounters"]

vitals_collection = db["vitals"]

prescriptions_collection = db["prescriptions"]

lab_orders_collection = db["lab_orders"]

radiology_orders_collection = db["radiology_orders"]

wards_collection = db["wards"]

beds_collection = db["beds"]

medicines_collection = db["medicines"]
medicine_batches_collection = db["medicine_batches"]

medicine_expiry_reports_collection = db["medicine_expiry_reports"]

encounter_versions_collection = db["encounter_versions"]

notifications_collection = db["notifications"]

invoices_collection = db["invoices"]

payments_collection = db["payments"]

email_verification_tokens_collection=db["email_verification_tokens"]

refresh_tokens_collection=db["refresh_tokens"]

password_reset_tokens_collection = db["password_reset_tokens"]

phone_verification_tokens_collection = db["phone_verification_tokens"]


rate_limit_collection = db["rate_limits"]

audit_logs_collection = db["audit_logs"]

async def connect_to_mongodb():
    try:
        await client.admin.command("ping")
        collections = await db.list_collection_names()
        if "users" not in collections:
            await db.create_collection("users")
            
        if "hospitals" not in collections:
            await db.create_collection("hospitals")
        
        if "patients" not in collections:
            await db.create_collection("patients")    
            
        await create_indexes()
        print("MongoDB connected successfully!")
    except Exception as error:
        print(f"MongoDB connection failed: {error}")
        raise



@asynccontextmanager
async def lifespan(app):
    await connect_to_mongodb()

    from app.core.expiry_scheduler import run_expiry_report_scheduler
    from app.core.appointment_scheduler import run_appointment_reminder_scheduler

    expiry_scheduler_task = asyncio.create_task(
        run_expiry_report_scheduler(),
        name="expiry-report-scheduler"
    )

    appointment_scheduler_task = asyncio.create_task(
        run_appointment_reminder_scheduler(),
        name="appointment-reminder-scheduler"
    )

    try:
        yield
    finally:
        tasks = [
            expiry_scheduler_task,
            appointment_scheduler_task
        ]

        for task in tasks:
            task.cancel()

        await asyncio.gather(*tasks, return_exceptions=True)

        await client.close()


    


async def create_indexes():
    await users_collection.create_index("email", unique=True)
    await email_verification_tokens_collection.create_index("token_hash",unique=True)
    await email_verification_tokens_collection.create_index("expires_at",expireAfterSeconds=0)
    
    await refresh_tokens_collection.create_index("token_hash", unique=True)
    await refresh_tokens_collection.create_index("expires_at", expireAfterSeconds=0)
    
    await password_reset_tokens_collection.create_index("token_hash", unique= True)
    await password_reset_tokens_collection.create_index("expires_at",expireAfterSeconds=0)
    
    await phone_verification_tokens_collection.create_index("token_hash")
    await phone_verification_tokens_collection.create_index("expires_at", expireAfterSeconds=0)
    
    await rate_limit_collection.create_index("expires_at",expireAfterSeconds=0)
    
    await audit_logs_collection.create_index("user_id")
    await audit_logs_collection.create_index("timestamp")
    await audit_logs_collection.create_index([("user_id", 1), ("timestamp", -1)])
    
    await hospitals_collection.create_index("registration_number", unique=True)
    
    await hospitals_collection.create_index([
        ("status", 1),
        ("created_at", -1)
    ])

    await patients_collection.create_index(
    [("hospital_id", 1), ("patient_number", 1)],
    unique=True
    )
    await patients_collection.create_index(
        [("hospital_id", 1), ("_id", 1)]
    )
    await patients_collection.create_index(
        [("hospital_id", 1), ("user_id", 1)],
        unique=True,
        partialFilterExpression={"user_id": {"$type": "objectId"}}
    )
    await patients_collection.create_index([
    ("hospital_id", 1),
    ("full_name", 1)
    ])
    await patients_collection.create_index([
        ("hospital_id", 1),
        ("phone_number", 1)
    ])
    await patients_collection.create_index([
        ("user_id", 1),
        ("is_deleted", 1)
    ])

    await appointments_collection.create_index([
        ("hospital_id", 1),
        ("doctor_id", 1),
        ("scheduled_at", 1),
        ("ends_at", 1)
    ])
    
    await medicine_expiry_reports_collection.create_index(
    [("hospital_id", 1), ("report_date", -1)],
    unique=True
    )

    await notifications_collection.create_index(
    [("hospital_id", 1), ("recipient_id", 1), ("created_at", -1)]
    )
    
    await notifications_collection.create_index(
        [
            ("hospital_id", 1),
            ("recipient_id", 1),
            ("dedupe_key", 1)
        ],
        unique=True,
        partialFilterExpression={
            "dedupe_key": {"$type": "string"}
        },
        name="unique_notification_dedupe"
    )
    
    await medicine_batches_collection.create_index([
        ("hospital_id", 1),
        ("medicine_id", 1),
        ("expiry_date", 1),
        ("status", 1)
    ])

    await notifications_collection.create_index([
        ("hospital_id", 1),
        ("recipient_id", 1),
        ("is_read", 1),
        ("created_at", -1)
    ])
    
    await invoices_collection.create_index(
        [("hospital_id", 1), ("invoice_number", 1)],
        unique=True
    )

    await invoices_collection.create_index([
        ("hospital_id", 1),
        ("patient_id", 1),
        ("created_at", -1)
    ])

    await invoices_collection.create_index([
        ("hospital_id", 1),
        ("status", 1),
        ("created_at", -1)
    ])

    await payments_collection.create_index([
        ("hospital_id", 1),
        ("invoice_id", 1),
        ("created_at", -1)
    ])

    await payments_collection.create_index([
        ("hospital_id", 1),
        ("patient_id", 1),
        ("created_at", -1)
    ])
    
    await payments_collection.create_index(
        [
            ("hospital_id", 1),
            ("invoice_id", 1)
        ],
        unique=True,
        partialFilterExpression={
            "payment_method": "razorpay",
            "status": "pending"
        },
        name="one_pending_razorpay_per_invoice"
    )
    
    await payments_collection.create_index(
        "gateway_order_id",
        unique=True,
        partialFilterExpression={
            "gateway_order_id": {"$type": "string"}
        },
        name="unique_razorpay_gateway_order"
    )

    await payments_collection.create_index(
        "gateway_payment_id",
        unique=True,
        partialFilterExpression={
            "gateway_payment_id": {"$type": "string"}
        },
        name="unique_razorpay_gateway_payment"
    )
    
    await departments_collection.create_index(
    [("hospital_id", 1), ("name", 1)],
    unique=True
    )

    await departments_collection.create_index(
        [("hospital_id", 1), ("status", 1)]
    )
    
    await doctor_profiles_collection.create_index(
    [("hospital_id", 1), ("user_id", 1)],
    unique=True
    )

    await doctor_profiles_collection.create_index(
        [("hospital_id", 1), ("department_ids", 1)]
    )

    await doctor_profiles_collection.create_index(
        [("hospital_id", 1), ("license_number", 1)],
        unique=True
    )
    
    await doctor_availability_collection.create_index(
        [
            ("hospital_id", 1),
            ("doctor_id", 1)
        ],
        unique=True
    )

    await encounter_versions_collection.create_index(
        [("hospital_id", 1), ("encounter_id", 1), ("version", 1)],
        unique=True,
        name="unique_encounter_version"
    )
    
    await lab_orders_collection.create_index(
    [("hospital_id", 1), ("doctor_id", 1), ("created_at", -1)],
    name="lab_orders_doctor_history"
    )

    await lab_orders_collection.create_index(
        [("hospital_id", 1), ("status", 1), ("created_at", -1)],
        name="lab_orders_status_history"
    )

    await lab_orders_collection.create_index(
        [("hospital_id", 1), ("encounter_id", 1)],
        name="lab_orders_encounter"
    )
    
    await medicines_collection.create_index(
    [("hospital_id", 1), ("medicine_name", 1)],
    unique=True,
    name="unique_medicine_per_hospital"
    )

    await medicine_batches_collection.create_index(
        [("hospital_id", 1), ("medicine_id", 1), ("batch_number", 1)],
        unique=True,
        name="unique_medicine_batch_per_hospital"
    )

    await medicine_batches_collection.create_index(
        [("hospital_id", 1), ("medicine_id", 1), ("status", 1), ("expiry_date", 1)],
        name="medicine_batch_fifo"
    )
    
    await medicine_batches_collection.create_index(
        [
            ("hospital_id", 1),
            ("medicine_id", 1),
            ("status", 1),
            ("created_at", 1),
            ("_id", 1)
        ],
        name="medicine_batch_fifo_created_at"
    )
    
    await radiology_orders_collection.create_index(
        [
            ("hospital_id", 1),
            ("doctor_id", 1),
            ("created_at", -1)
        ],
        name="radiology_doctor_history"
    )

    await radiology_orders_collection.create_index(
        [
            ("hospital_id", 1),
            ("status", 1),
            ("created_at", -1)
        ],
        name="radiology_status_history"
    )
    
    await beds_collection.create_index(
        [
            ("hospital_id", 1),
            ("ward_id", 1),
            ("bed_number", 1)
        ],
        unique=True,
        name="unique_bed_per_ward"
    )
    
    await users_collection.create_index([
        ("hospital_id", 1),
        ("account_status", 1),
        ("role", 1)
    ], name="dashboard_staff_lookup")

    await appointments_collection.create_index([
        ("hospital_id", 1),
        ("scheduled_at", 1),
        ("status", 1)
    ], name="dashboard_appointment_metrics")
    
    await appointments_collection.create_index(
        [
            ("scheduled_at", 1),
            ("status", 1)
        ],
        name="appointment_reminder_lookup"
    )

    await encounters_collection.create_index([
        ("hospital_id", 1),
        ("created_at", -1),
        ("status", 1)
    ], name="dashboard_encounter_metrics")

    await encounters_collection.create_index([
        ("hospital_id", 1),
        ("doctor_id", 1),
        ("completed_at", -1)
    ], name="dashboard_doctor_completed_encounters")

    await prescriptions_collection.create_index([
        ("hospital_id", 1),
        ("doctor_id", 1),
        ("created_at", -1),
        ("status", 1)
    ], name="dashboard_prescription_metrics")

    await payments_collection.create_index([
        ("hospital_id", 1),
        ("status", 1),
        ("created_at", -1)
    ], name="dashboard_payment_metrics")

    await payments_collection.create_index([
        ("hospital_id", 1),
        ("status", 1),
        ("updated_at", -1)
    ], name="dashboard_refund_metrics")

    await invoices_collection.create_index([
        ("hospital_id", 1),
        ("status", 1),
        ("balance_due", 1)
    ], name="dashboard_outstanding_invoices")

    await medicine_batches_collection.create_index([
        ("hospital_id", 1),
        ("status", 1),
        ("expiry_date", 1)
    ], name="dashboard_expiry_metrics")