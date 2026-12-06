from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    HRFlowable
)


BACKEND_DIR = Path(__file__).resolve().parents[2]


def safe_text(value):
    return escape(str(value)) if value is not None else "N/A"


def generate_prescription_pdf(
    prescription: dict,
    patient: dict,
    hospital: dict,
    doctor: dict
) -> BytesIO:

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="HospitalTitle",
        parent=styles["Title"],
        fontSize=19,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=5
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=12,
        spaceAfter=7
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["Normal"],
        fontSize=9,
        leading=13
    ))

    story = []

    
    story.append(Paragraph(
        safe_text(hospital.get("name")),
        styles["HospitalTitle"]
    ))

    story.append(Paragraph(
        safe_text(hospital.get("address")),
        ParagraphStyle(
            name="HospitalAddress",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=9
        )
    ))

    story.append(Paragraph(
        f"Phone: {safe_text(hospital.get('phone_number'))} "
        f"| Email: {safe_text(hospital.get('email'))}",
        ParagraphStyle(
            name="HospitalContact",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=9
        )
    ))

    story.append(Spacer(1, 5 * mm))
    story.append(HRFlowable(
        width="100%",
        color=colors.HexColor("#17365D")
    ))

    story.append(Paragraph(
        "MEDICAL PRESCRIPTION",
        ParagraphStyle(
            name="PrescriptionTitle",
            parent=styles["Heading1"],
            alignment=TA_CENTER,
            fontSize=15,
            spaceBefore=10
        )
    ))

    story.append(Paragraph(
        f"Prescription ID: {safe_text(prescription.get('_id'))}",
        styles["SmallText"]
    ))

    story.append(Paragraph(
    f"Encounter ID: {safe_text(prescription.get('encounter_id'))}",
    styles["SmallText"]
    ))
    
    story.append(Paragraph(
        f"Date: {safe_text(prescription.get('created_at').strftime('%d-%m-%Y %I:%M %p') if prescription.get('created_at') else 'N/A')}",
        styles["SmallText"]
    ))

    
    story.append(Paragraph(
        "Patient Information",
        styles["SectionHeading"]
    ))

    patient_data = [
        ["Patient Name", safe_text(patient.get("full_name"))],
        ["Patient Number", safe_text(patient.get("patient_number"))],
        ["Date of Birth", safe_text(patient.get("date_of_birth"))],
        ["Gender", safe_text(patient.get("gender"))],
        ["Blood Group", safe_text(patient.get("blood_group"))],
        ["Phone", safe_text(patient.get("phone_number"))]
    ]

    patient_table = Table(
        patient_data,
        colWidths=[40 * mm, 125 * mm]
    )

    patient_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF0F8")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 7)
    ]))

    story.append(patient_table)

    
    story.append(Paragraph(
        "Prescribing Doctor",
        styles["SectionHeading"]
    ))

    story.append(Paragraph(
        safe_text(doctor.get("full_name")),
        styles["Normal"]
    ))

    
    story.append(Paragraph(
        "Prescribed Medicines",
        styles["SectionHeading"]
    ))

    medicine_data = [[
        "Medicine",
        "Form / Strength",
        "Dosage",
        "Frequency",
        "Duration",
        "Quantity"
    ]]

    for medicine in prescription.get("medicines", []):

        medicine_data.append([
            Paragraph(safe_text(medicine.get("medicine_name")), styles["SmallText"]),
            Paragraph(
                f"{safe_text(medicine.get('form'))} / "
                f"{safe_text(medicine.get('strength'))}",
                styles["SmallText"]
            ),
            Paragraph(safe_text(medicine.get("dosage")), styles["SmallText"]),
            Paragraph(safe_text(medicine.get("frequency")), styles["SmallText"]),
            f"{medicine.get('duration_days', 'N/A')} days",
            str(medicine.get("quantity", "N/A"))
        ])

    medicine_table = Table(
        medicine_data,
        colWidths=[
            34 * mm,
            31 * mm,
            27 * mm,
            23 * mm,
            25 * mm,
            25 * mm
        ],
        repeatRows=1
    )

    medicine_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(medicine_table)

    
    story.append(Paragraph(
        "Special Instructions",
        styles["SectionHeading"]
    ))

    for index, medicine in enumerate(
        prescription.get("medicines", []), start=1
    ):
        instructions = safe_text(medicine.get("instructions") or "None")

        story.append(Paragraph(
            f"{index}. {safe_text(medicine.get('medicine_name'))}: "
            f"{instructions}",
            styles["SmallText"]
        ))

    if prescription.get("notes"):
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(
            f"Doctor's Notes: {safe_text(prescription['notes'])}",
            styles["SmallText"]
        ))

    
    story.append(Spacer(1, 12 * mm))

    
    signature_path = doctor.get("signature_path")

    if not signature_path:
        raise ValueError("Doctor signature is missing")

    relative_path = Path(signature_path)

    if (
        relative_path.is_absolute()
        or ".." in relative_path.parts
        or relative_path.parts[:2] != ("uploads", "doctor_signatures")
        or relative_path.suffix.lower() != ".png"
    ):
        raise ValueError("Invalid doctor signature path")

    absolute_path = (BACKEND_DIR / relative_path).resolve()

    signature_directory = (
        BACKEND_DIR / "uploads" / "doctor_signatures"
    ).resolve()

    if (
        not absolute_path.is_relative_to(signature_directory)
        or not absolute_path.is_file()
    ):
        raise ValueError("Doctor signature file not found")

    with open(absolute_path, "rb") as signature_file:
        png_header = signature_file.read(8)

    if png_header != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid doctor signature image")

    story.append(Image(
        str(absolute_path),
        width=35 * mm,
        height=18 * mm,
        kind="proportional"
    ))


    story.append(Paragraph(
        f"Dr. {safe_text(doctor.get('full_name'))}",
        styles["Normal"]
    ))

    story.append(Paragraph(
        "Digitally signed prescription",
        styles["SmallText"]
    ))

    story.append(Spacer(1, 10 * mm))

    story.append(HRFlowable(
        width="100%",
        color=colors.grey
    ))

    story.append(Paragraph(
        "This prescription was generated electronically by MedCore HMS.",
        ParagraphStyle(
            name="Footer",
            parent=styles["Normal"],
            fontSize=8,
            alignment=TA_CENTER,
            textColor=colors.grey
        )
    ))

    document.build(story)

    buffer.seek(0)

    return buffer
