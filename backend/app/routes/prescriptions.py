from datetime import datetime, timezone
import logging
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.database import prescriptions_collection,patients_collection,encounters_collection,client,medicines_collection,hospitals_collection,users_collection

from app.core.security import get_current_user
from app.core.permissions import has_permission
from app.models.prescription import PrescriptionCreate,PrescriptionUpdate

from app.core.audit import create_audit_log
from app.core.notification_service import create_notification

from app.core.pharmacy_inventory import deduct_stock_fifo

from fastapi.responses import StreamingResponse

from app.core.prescription_pdf import generate_prescription_pdf

from app.core.low_stock_alerts import check_low_stock_and_notify

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])

logger = logging.getLogger(__name__)


async def notify_prescription_patient(
    prescription: dict,
    notification_type: str,
    title: str,
    message: str,
    event_key: str
):
    try:
        patient = await patients_collection.find_one(
            {
                "_id": prescription["patient_id"],
                "hospital_id": prescription["hospital_id"],
                "is_deleted": False
            },
            {"user_id": 1}
        )

        if not patient or not patient.get("user_id"):
            return

        await create_notification(
            hospital_id=prescription["hospital_id"],
            recipient_id=patient["user_id"],
            notification_type=notification_type,
            title=title,
            message=message,
            data={
                "prescription_id": str(prescription["_id"]),
                "patient_id": str(prescription["patient_id"]),
                "encounter_id": str(prescription["encounter_id"])
            },
            dedupe_key=f"prescription:{prescription['_id']}:{event_key}:{patient['user_id']}"
        )
    except Exception:
        logger.exception(
            "Failed to send %s notification for prescription %s",
            notification_type,
            prescription.get("_id")
        )

def validate_object_id(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid ID")

    return ObjectId(value)


def serialize_prescription(prescription: dict):
    return {
        "id": str(prescription["_id"]),
        "hospital_id": str(prescription["hospital_id"]),
        "patient_id": str(prescription["patient_id"]),
        "encounter_id": str(prescription["encounter_id"]),
        "doctor_id": str(prescription["doctor_id"]),
        "medicines": prescription["medicines"],
        "notes": prescription.get("notes"),
        "status": prescription["status"],
        "created_at": prescription["created_at"],
        "updated_at": prescription["updated_at"]
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_prescription(
    prescription_data: PrescriptionCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can prescribe medicines")

    if not has_permission(current_user["role"], "prescriptions:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    patient = await patients_collection.find_one({
        "_id": prescription_data.patient_id,
        "hospital_id": hospital_id,
        "is_deleted": False
    })

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    encounter = await encounters_collection.find_one({
        "_id": prescription_data.encounter_id,
        "patient_id": prescription_data.patient_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"],
        "status": "open"
    })

    if not encounter:
        raise HTTPException(status_code=404, detail="Open encounter not found")

    for medicine in prescription_data.medicines:
        inventory_medicine = await medicines_collection.find_one({
            "_id": medicine.medicine_id,
            "hospital_id": hospital_id
        })

        if not inventory_medicine:
            raise HTTPException(
                status_code=404,
                detail=f"Medicine {medicine.medicine_id} not found in hospital inventory"
            )
        
    now = datetime.now(timezone.utc)

    prescription_document = {
        "hospital_id": hospital_id,
        "patient_id": prescription_data.patient_id,
        "encounter_id": prescription_data.encounter_id,
        "doctor_id": current_user["_id"],
        "medicines": [
            {
                **medicine.model_dump(),
                "dispensed_quantity": 0
            }
            for medicine in prescription_data.medicines
        ],
        "notes": prescription_data.notes,
        "status": "pending",
        "created_at": now,
        "updated_at": now
    }

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await prescriptions_collection.insert_one(
                prescription_document,
                session=session
            )

            await create_audit_log(
                user_id=current_user["_id"],
                action="prescription_created",
                resource_type="prescription",
                resource_id=result.inserted_id,
                details={
                    "patient_id": str(prescription_data.patient_id),
                    "encounter_id": str(prescription_data.encounter_id)
                },
                session=session
            )

    prescription_document["_id"] = result.inserted_id

    await notify_prescription_patient(
        prescription_document,
        "prescription_created",
        "New Prescription",
        "Your doctor has issued a new prescription.",
        "created"
    )

    return serialize_prescription(prescription_document)


@router.get("/{prescription_id}")
async def get_prescription(
    prescription_id: str,
    current_user: dict = Depends(get_current_user)
):
    prescription_id = validate_object_id(prescription_id)
    role = current_user["role"]
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    if role == "doctor":
        if not has_permission(role, "prescriptions:create"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": prescription_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role == "pharmacist":
        if not has_permission(role, "prescriptions:verify"):
            raise HTTPException(status_code=403, detail="Permission denied")

        query = {
            "_id": prescription_id,
            "hospital_id": hospital_id
        }

    else:
        raise HTTPException(status_code=403, detail="Permission denied")

    prescription = await prescriptions_collection.find_one(query)

    if not prescription:
        raise HTTPException(status_code=404, detail="Prescription not found")

    return serialize_prescription(prescription)




@router.put("/{prescription_id}")
async def update_prescription(
    prescription_id: str,
    update_data: PrescriptionUpdate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Only doctors can update prescriptions")

    if not has_permission(current_user["role"], "prescriptions:create"):
        raise HTTPException(status_code=403, detail="Permission denied")

    prescription_id = validate_object_id(prescription_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital not assigned")

    query = {
        "_id": prescription_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"],
        "status": "pending"
    }

    update_fields = update_data.model_dump(exclude_unset=True)

    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields provided")

    if "medicines" in update_fields:
        for medicine in update_fields["medicines"]:
            inventory_medicine = await medicines_collection.find_one({
                "_id": medicine["medicine_id"],
                "hospital_id": hospital_id
            })

            if not inventory_medicine:
                raise HTTPException(
                    status_code=404,
                    detail=f"Medicine {medicine['medicine_id']} not found in hospital inventory"
                )

    update_fields["updated_at"] = datetime.now(timezone.utc)

    async def update_operation(session):
        result = await prescriptions_collection.update_one(
            query,
            {"$set": update_fields},
            session=session
        )

        if result.matched_count == 0:
            raise HTTPException(
                status_code=404,
                detail="Pending prescription not found"
            )

        await create_audit_log(
            user_id=current_user["_id"],
            action="prescription_updated",
            resource_type="prescription",
            resource_id=prescription_id,
            details={
                "updated_fields": list(update_fields.keys())
            },
            session=session
        )

    async with await client.start_session() as session:
        await session.with_transaction(update_operation)

    updated_prescription = await prescriptions_collection.find_one({
        "_id": prescription_id,
        "hospital_id": hospital_id,
        "doctor_id": current_user["_id"]
    })

    return serialize_prescription(updated_prescription)




@router.patch("/{prescription_id}/verify")
async def verify_prescription(
    prescription_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(status_code=403, detail="Only pharmacists can verify prescriptions")

    if not has_permission(current_user["role"], "prescriptions:verify"):
        raise HTTPException(status_code=403, detail="Permission denied")

    prescription_id = validate_object_id(prescription_id)
    hospital_id = current_user.get("hospital_id")

    query = {
        "_id": prescription_id,
        "hospital_id": hospital_id,
        "status": "pending"
    }

    now = datetime.now(timezone.utc)

    async with await client.start_session() as session:
        async with session.start_transaction():
            result = await prescriptions_collection.update_one(
                query,
                {
                    "$set": {
                        "status": "verified",
                        "updated_at": now
                    }
                },
                session=session
            )

            if result.modified_count == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Prescription cannot be verified"
                )

            await create_audit_log(
                user_id=current_user["_id"],
                action="prescription_verified",
                resource_type="prescription",
                resource_id=prescription_id,
                session=session
            )

    prescription = await prescriptions_collection.find_one({
        "_id": prescription_id,
        "hospital_id": hospital_id
    })

    await notify_prescription_patient(
        prescription,
        "prescription_verified",
        "Prescription Verified",
        "Your prescription has been verified by the pharmacy.",
        "verified"
    )

    return serialize_prescription(prescription)






@router.patch("/{prescription_id}/dispense")
async def dispense_prescription(
    prescription_id: str,
    medicine_index: int,
    quantity: int,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "pharmacist":
        raise HTTPException(
            status_code=403,
            detail="Only pharmacists can dispense medicines"
        )

    if not has_permission(current_user["role"], "medicines:dispense"):
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    if medicine_index < 0 or quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid medicine index or quantity"
        )

    prescription_id = validate_object_id(prescription_id)
    hospital_id = current_user.get("hospital_id")

    if not hospital_id:
        raise HTTPException(
            status_code=400,
            detail="Hospital not assigned"
        )

    async def dispense_operation(session):
        now = datetime.now(timezone.utc)

        prescription = await prescriptions_collection.find_one(
            {
                "_id": prescription_id,
                "hospital_id": hospital_id,
                "status": {"$in": ["verified", "partially_dispensed"]}
            },
            session=session
        )

        if not prescription:
            raise HTTPException(
                status_code=404,
                detail="Verified prescription not found"
            )

        medicines = prescription["medicines"]

        if medicine_index >= len(medicines):
            raise HTTPException(
                status_code=404,
                detail="Medicine not found"
            )

        medicine = medicines[medicine_index]

        remaining = (
            medicine["quantity"]
            - medicine.get("dispensed_quantity", 0)
        )

        if quantity > remaining:
            raise HTTPException(
                status_code=409,
                detail=f"Only {remaining} units remain to be dispensed"
            )

        medicine_id = medicine["medicine_id"]

        allocations = await deduct_stock_fifo(
            medicine_id=medicine_id,
            hospital_id=hospital_id,
            required_quantity=quantity,
            session=session
        )

        medicines[medicine_index]["dispensed_quantity"] = (
            medicine.get("dispensed_quantity", 0) + quantity
        )

        all_dispensed = all(
            item.get("dispensed_quantity", 0) >= item["quantity"]
            for item in medicines
        )

        new_status = (
            "dispensed"
            if all_dispensed
            else "partially_dispensed"
        )

        result = await prescriptions_collection.update_one(
            {
                "_id": prescription_id,
                "hospital_id": hospital_id,
                "status": prescription["status"]
            },
            {
                "$set": {
                    "medicines": medicines,
                    "status": new_status,
                    "updated_at": now
                }
            },
            session=session
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=409,
                detail="Prescription changed. Please retry"
            )

        await create_audit_log(
            user_id=current_user["_id"],
            action="medicine_dispensed",
            resource_type="prescription",
            resource_id=prescription_id,
            details={
                "medicine_index": medicine_index,
                "medicine_id": str(medicine_id),
                "quantity": quantity,
                "batch_allocations": [
                    {
                        "batch_id": str(item["batch_id"]),
                        "batch_number": item["batch_number"],
                        "quantity": item["quantity"]
                    }
                    for item in allocations
                ]
            },
            session=session
        )

        return medicine_id

    async with await client.start_session() as session:
        medicine_id_for_alert = await session.with_transaction(
            dispense_operation
        )

    try:
        await check_low_stock_and_notify(
            medicine_id=medicine_id_for_alert,
            hospital_id=hospital_id
        )
    except Exception:
        logger.exception(
            "Low-stock notification failed after dispensing medicine %s",
            medicine_id_for_alert
        )

    updated_prescription = await prescriptions_collection.find_one({
        "_id": prescription_id,
        "hospital_id": hospital_id
    })

    if not updated_prescription:
        raise HTTPException(
            status_code=404,
            detail="Prescription not found after dispensing"
        )

    await notify_prescription_patient(
        updated_prescription,
        "prescription_dispensed",
        "Prescription Dispensed",
        (
            "All medicines in your prescription have been dispensed."
            if updated_prescription["status"] == "dispensed"
            else "Part of your prescription has been dispensed."
        ),
        f"dispensed:{updated_prescription['updated_at'].isoformat()}"
    )

    return serialize_prescription(updated_prescription)



@router.get("/{prescription_id}/pdf")
async def download_prescription_pdf(
    prescription_id: str,
    current_user: dict = Depends(get_current_user)
):
    prescription_id = validate_object_id(prescription_id)

    role = current_user["role"]


    if role == "doctor":
        if not has_permission(role, "prescriptions:create"):
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )

        hospital_id = current_user.get("hospital_id")

        if not hospital_id:
            raise HTTPException(
                status_code=400,
                detail="Hospital not assigned"
            )

        query = {
            "_id": prescription_id,
            "hospital_id": hospital_id,
            "doctor_id": current_user["_id"]
        }

    elif role == "patient":
        patient_profile = await patients_collection.find_one({
            "user_id": current_user["_id"],
            "is_deleted": False
        })

        if not patient_profile:
            raise HTTPException(
                status_code=404,
                detail="Patient profile not found"
            )

        hospital_id = patient_profile["hospital_id"]

        query = {
            "_id": prescription_id,
            "hospital_id": hospital_id,
            "patient_id": patient_profile["_id"]
        }

    else:
        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    
    prescription = await prescriptions_collection.find_one(query)

    if not prescription:
        raise HTTPException(
            status_code=404,
            detail="Prescription not found"
        )

    
    patient = await patients_collection.find_one({
        "_id": prescription["patient_id"],
        "hospital_id": hospital_id,
        "is_deleted": False
    })

    hospital = await hospitals_collection.find_one({
        "_id": hospital_id
    })

    doctor = await users_collection.find_one({
        "_id": prescription["doctor_id"],
        "role": "doctor",
        "hospital_id": hospital_id
    })

    if not patient or not hospital or not doctor:
        raise HTTPException(
            status_code=404,
            detail="Required prescription information not found"
        )

    if not doctor.get("signature_path"):
        raise HTTPException(
            status_code=409,
            detail="Doctor has not uploaded a digital signature"
        )

   
    try:
        pdf_buffer = generate_prescription_pdf(
            prescription=prescription,
            patient=patient,
            hospital=hospital,
            doctor=doctor
        )

    except (ValueError, OSError):
        raise HTTPException(
            status_code=500,
            detail="Unable to generate prescription PDF"
        )

    filename = f"prescription_{prescription_id}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
