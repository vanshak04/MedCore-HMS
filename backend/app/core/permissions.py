ROLE_PERMISSIONS = {
    "super_admin": {
        "hospitals:create",
        "hospitals:manage",
        "staff:manage",
        "subscriptions:manage",
        "analytics:global:read"
    },
    "hospital_admin": {
        "hospital:manage",
        "departments:manage",
        "staff:manage",
        "beds:manage",
        "analytics:hospital:read",
        "billing_config:manage",
        "patients:create",
        "patients:read",
        "patients:update",
        "patients:delete",
        "appointments:manage"
    },
    "doctor": {
        "patients:read:assigned",
        "encounters:create",
        "encounters:read",
        "encounters:update",
        "emr:create",
        "emr:update",
        "prescriptions:create",
        "lab_orders:create",
        "radiology_orders:create",
        "radiology_orders:read",
        "radiology_reports:read",
        "availability:manage",
        "appointments:read:own",
        "appointments:complete:own",
        "vitals:create"
    },
    "nurse": {
        "patients:read:assigned",
        "vitals:create",
        "medication_notes:create",
        "wards:manage"
    },
    "receptionist": {
        "patients:create",
        "patients:read",
        "appointments:manage",
        "invoices:create"
    },
    "lab_technician": {
        "lab_orders:read",
        "lab_results:create",
        "lab_reports:approve"
    },
    "pharmacist": {
        "prescriptions:verify",
        "medicines:dispense",
        "inventory:manage"
    },
    "accountant": {
        "financial_reports:read",
        "insurance_claims:manage",
        "payments:reconcile"
    },
    "patient": {
        "records:read:own",
        "appointments:manage:own",
        "appointments:read:own",
        "appointments:book:own",
        "reports:download:own",
        "payments:manage:own"
    },
    "radiology_technician": {
        "radiology_orders:read",
        "radiology:process"
    },
    "radiologist": {
        "radiology_orders:read",
        "radiology_reports:create",
        "radiology_reports:approve"
    }
}


def has_permission(role: str, permission: str) -> bool:
    role_permissions = ROLE_PERMISSIONS.get(role, set())
    return permission in role_permissions

def get_role_permissions(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))