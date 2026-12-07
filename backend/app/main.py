from app.core.config import environment
from fastapi import FastAPI
from app.core.database import lifespan
from app.routes.auth import router
from app.core.rate_limiter import rate_limit_middleware
from app.routes.hospital import router as hospital_router
from app.routes.patient import router as patient_router
from app.routes.departments import router as department_router
from app.routes.doctor_profiles import router as doctor_profile_router
from app.routes.doctor_availability import router as doctor_availability_router
from app.routes.appointment import router as appointment_router
from app.routes import encounters, vitals, prescriptions, lab_orders, radiology_orders, wards_beds, pharmacy, users, notifications, billing, payments, patient_portal, dashboard, search
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="MedCore HMS API",
    description="""
    MedCore HMS is a Hospital Management System API.

    Provides services for:
    - Authentication and authorization
    - Hospital and department management
    - Patient management
    - Doctor profiles and availability
    - Appointments
    - Electronic Medical Records
    - Prescriptions
    - Laboratory and radiology
    - Pharmacy and inventory
    - Billing and payments
    - Patient portal
    - Notifications
    - Role-based dashboards
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
         "https://medcore-hms.netlify.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(rate_limit_middleware)

app.include_router(router)

app.include_router(hospital_router)

app.include_router(patient_router)

app.include_router(encounters.router)

app.include_router(vitals.router)

app.include_router(prescriptions.router)

app.include_router(lab_orders.router)

app.include_router(radiology_orders.router)

app.include_router(wards_beds.router)

app.include_router(pharmacy.router)

app.include_router(users.router)

app.include_router(notifications.router)

app.include_router(billing.router)

app.include_router(payments.router)

app.include_router(patient_portal.router)

app.include_router(department_router)

app.include_router(doctor_profile_router)

app.include_router(doctor_availability_router)

app.include_router(appointment_router)

app.include_router(dashboard.router)

app.include_router(search.router)



@app.get("/health")
def health_check():
    return {"status": "healthy", "message": "MedCore HMS backend is running", "environment": environment}