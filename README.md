# MedCore HMS

**MedCore HMS** is a web-based Hospital Management System designed to centralize hospital administration, patient management, clinical workflows, appointments, pharmacy operations, and other healthcare processes.

The project uses a React frontend, FastAPI backend, and MongoDB database.

## Features

- Role-based authentication and authorization
- Hospital and department management
- Patient registration and management
- Doctor profiles and availability
- Appointment scheduling, cancellation, and rescheduling
- Electronic Medical Records (EMR)
- Patient vitals and clinical documentation
- Prescription management and PDF generation
- Laboratory orders and reports
- Radiology orders and reports
- Pharmacy and medicine inventory management
- Billing and financial operations
- Patient portal
- Role-specific dashboards
- Notifications
- Audit logging
- Staff management

## Technology Stack

| Layer           | Technologies                  |
| --------------- | ----------------------------- |
| Frontend        | React, TypeScript, Vite       |
| Styling         | Tailwind CSS                  |
| Routing         | React Router                  |
| Backend         | Python, FastAPI               |
| Validation      | Pydantic                      |
| Database        | MongoDB                       |
| Database Driver | PyMongo Async                 |
| Authentication  | JWT, refresh tokens           |
| Infrastructure  | Docker, Docker Compose, Nginx |
| Version Control | Git, GitHub                   |

## User Roles

- Super Admin
- Hospital Admin
- Doctor
- Nurse
- Receptionist
- Laboratory Technician
- Radiology Technician
- Radiologist
- Pharmacist
- Accountant
- Patient

## Project Structure

```text
MedCore-HMS/
├── backend/
│   ├── app/
│   ├── scripts/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   ├── public/
│   └── package.json
├── nginx/
├── .github/
│   └── workflows/
├── docker-compose.yml
├── .dockerignore
├── .gitignore
└── README.md
```

## Prerequisites

- Python 3.13 or compatible version
- Node.js and npm
- MongoDB instance
- Git
- Docker Desktop (optional)

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/vanshak04/MedCore-HMS.git
cd MedCore-HMS
```

### 2. Backend Setup

Open a terminal in the project root:

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Configure the backend environment variables in `backend/.env`.

Start the backend:

```bash
uvicorn app.main:app --reload
```

Backend:

`http://127.0.0.1:8000`

### 3. Frontend Setup

Open another terminal in the project root:

```powershell
cd frontend
npm install
npm run dev
```

Frontend:

`http://localhost:5173`

## API Documentation

FastAPI provides interactive API documentation:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Docker Setup

From the project root:

```bash
docker compose up --build -d
```

Check running containers:

```bash
docker compose ps
```

View logs:

```bash
docker compose logs -f
```

Stop services:

```bash
docker compose down
```

## Environment Configuration

The application requires environment-specific configuration for services such as:

- MongoDB connection
- Authentication and token security
- Email delivery
- Frontend and backend URLs
- Payment integration
- SMS and phone verification

Create the required environment files locally. Never commit `.env` files, credentials, API keys, private keys, or production secrets.

## Security

The project includes security-related mechanisms such as authentication, role-based access control, password hashing, token management, rate limiting, input validation, and audit logging.

A production deployment requires additional security review, infrastructure hardening, access-control validation, secure backups, and applicable healthcare privacy and regulatory compliance verification.

**MedCore HMS should not be used with real patient data in production until those requirements have been independently assessed and satisfied.**

## Project Status

MedCore HMS is an actively developed project. Features and workflows have been implemented across its frontend and backend. Deployment, integration, security, and production-readiness validation remain necessary.

## License

No open-source license has been assigned yet. All rights are reserved by the project owner unless a license is added.
