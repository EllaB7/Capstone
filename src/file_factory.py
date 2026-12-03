"""Generate realistic multi-format synthetic files aligned with Syneos/CRO tiers."""
import csv
from pathlib import Path

from docx import Document
from faker import Faker
from fpdf import FPDF
from openpyxl import Workbook
from pptx import Presentation

TIERS = ["Public", "Internal", "Confidential", "Restricted"]
TIER_WEIGHTS = [0.25, 0.35, 0.25, 0.15]


def _build_content(tier: str, edge_case: str, fake: Faker, rng) -> tuple[str, list[list[str]]]:
    study_id = f"SYN-{rng.integers(100, 999)}"
    patient_name = fake.name()
    subject_id = f"SUBJ-{rng.integers(1000, 9999)}"
    drug_arm = str(rng.choice(["Active Compound BX-402 (50mg)", "Placebo Control"]))

    if edge_case == "ssn_lookalike":
        fake_ssn_pattern = f"{rng.integers(100,899)}-{rng.integers(10,99)}-{rng.integers(1000,9999)}"
        text = (
            f"INTERNAL LOGISTICS & SUPPLY TRACKING MEMO\n"
            f"Warehouse Batch Reference: {fake_ssn_pattern}\n"
            f"Shipment Origin: {fake.city()} Distribution Center\n"
            f"Notes: Standard cold-chain packaging calibration check completed. "
            f"Reference ID {fake_ssn_pattern} corresponds to pallet lot tracking only; no personal records."
        )
        rows = [
            ["Pallet_Tracking_ID", "Warehouse_City", "Temperature_C", "Status"],
            [fake_ssn_pattern, fake.city(), "4.2", "Cleared"],
            [f"{rng.integers(100,899)}-{rng.integers(10,99)}-{rng.integers(1000,9999)}", fake.city(), "3.9", "In Transit"],
        ]
        return text, rows

    if tier == "Public":
        text = (
            f"SYNEOS HEALTH PRESS RELEASE -- FOR IMMEDIATE RELEASE\n"
            f"Global Clinical Research Expansion Update ({fake.date()})\n"
            f"Syneos Health announced expanded patient recruitment initiatives for Phase II oncology "
            f"and neurology clinical trials across North America and Europe. For media inquiries, "
            f"contact media@syneoshealth.com or visit our public investor relations portal."
        )
        rows = [
            ["Region", "Therapeutic_Area", "Public_Sites_Active", "Recruitment_Status"],
            ["North America", "Oncology", "42", "Open"],
            ["Europe", "Neurology", "28", "Open"],
        ]
        return text, rows

    if tier == "Internal":
        text = (
            f"INTERNAL OPERATIONS & IT STANDARD OPERATING PROCEDURE\n"
            f"Document Owner: {fake.name()} | Department: Corporate Operations\n"
            f"Summary: Routine weekly status update covering SharePoint folder hygiene, "
            f"conference room booking guidelines, and Q3 internal town hall scheduling. "
            f"Do not distribute externally without manager approval."
        )
        rows = [
            ["Task_Item", "Owner_Role", "Target_Quarter", "Status"],
            ["SharePoint Archive Cleanup", "IT Admin", "Q3", "In Progress"],
            ["Onboarding Checklist Review", "HR Coordinator", "Q3", "Complete"],
        ]
        return text, rows

    if tier == "Confidential":
        if edge_case == "blinded_data":
            text = (
                f"CONFIDENTIAL -- BLINDED CLINICAL TRIAL BIOMARKER SUMMARY ({study_id})\n"
                f"Notice: Subject identifiers are pseudonymized. Treatment arm assignments remain blinded.\n"
                f"Subject {subject_id}: Baseline vital signs stable; Week 4 lab panel within protocol limits."
            )
            rows = [
                ["Study_ID", "Pseudonymized_Subject_ID", "Visit", "Heart_Rate_BPM", "Arm_Status"],
                [study_id, subject_id, "Week 4", "72", "BLINDED"],
                [study_id, f"SUBJ-{rng.integers(1000,9999)}", "Week 4", "68", "BLINDED"],
            ]
        else:
            text = (
                f"CONFIDENTIAL -- INTERNAL EMPLOYEE ROSTER & VENDOR AGREEMENT\n"
                f"Employee: {patient_name} | Work Email: {fake.email()} | Phone: {fake.phone_number()}\n"
                f"Role: Senior Clinical Research Associate | Location: {fake.city()}, {fake.state_abbr()}\n"
                f"Governed under standard corporate confidentiality and vendor non-disclosure terms."
            )
            rows = [
                ["Employee_Name", "Email", "Department", "Office_Location"],
                [patient_name, fake.email(), "Clinical Operations", fake.city()],
                [fake.name(), fake.email(), "Biostatistics", fake.city()],
            ]
        return text, rows

    subtype = str(rng.choice(["unblinded_trial", "patient_safety_phi", "ma_deal", "hr_investigation"]))
    if subtype == "unblinded_trial":
        text = (
            f"RESTRICTED -- UNBLINDED CLINICAL TRIAL TREATMENT ALLOCATION ({study_id})\n"
            f"STRICTLY CONFIDENTIAL: Contains unblinded randomization key linking patient identity to treatment arm.\n"
            f"Patient Name: {patient_name} | Subject ID: {subject_id} | DOB: {fake.date_of_birth(minimum_age=25, maximum_age=75)}\n"
            f"Assigned Treatment Arm: {drug_arm} | Primary Efficacy Endpoint Score: 84.6%"
        )
        rows = [
            ["Study_ID", "Subject_ID", "Patient_Full_Name", "DOB", "Unblinded_Treatment_Arm"],
            [study_id, subject_id, patient_name, str(fake.date_of_birth(minimum_age=25, maximum_age=75)), drug_arm],
            [study_id, f"SUBJ-{rng.integers(1000,9999)}", fake.name(), str(fake.date_of_birth(minimum_age=25, maximum_age=75)), "Placebo Control"],
        ]
    elif subtype == "patient_safety_phi":
        text = (
            f"RESTRICTED -- SERIOUS ADVERSE EVENT (SAE) & PATIENT SAFETY FOLLOW-UP ({study_id})\n"
            f"Protected Health Information (PHI): Patient {patient_name} (SSN: {fake.ssn()})\n"
            f"Diagnosis: Grade 3 hepatotoxicity reported 48 hours post-infusion. Follow-up MRI scheduled at {fake.company()} Medical Center."
        )
        rows = [
            ["Patient_Name", "SSN", "Study_ID", "Adverse_Event", "Follow_Up_Date"],
            [patient_name, fake.ssn(), study_id, "Grade 3 Hepatotoxicity", str(fake.date())],
        ]
    elif subtype == "ma_deal":
        text = (
            f"RESTRICTED -- PROJECT TITAN MERGERS & ACQUISITIONS DUE DILIGENCE\n"
            f"Material Non-Public Information (MNPI): Valuation model and acquisition term sheet for target CRO BioCore Labs.\n"
            f"Proposed Purchase Price: $1.45B | Board Vote Scheduled: {fake.date()}."
        )
        rows = [
            ["Target_Entity", "Proposed_Valuation_USD", "Deal_Stage", "Lead_Counsel"],
            ["BioCore Labs Inc.", "$1,450,000,000", "Definitive Term Sheet", fake.name()],
        ]
    else:
        text = (
            f"RESTRICTED -- PRIVILEGED HR & LEGAL COMPLIANCE INVESTIGATION\n"
            f"Attorney-Client Privileged: Whistleblower allegation inquiry regarding clinical site protocol deviation.\n"
            f"Complainant: {patient_name} | Subject of Investigation: {fake.name()} | Status: Active Legal Hold."
        )
        rows = [
            ["Case_ID", "Complainant", "Subject", "Legal_Hold_Status"],
            [f"INV-{rng.integers(100,999)}", patient_name, fake.name(), "Active Hold"],
        ]
    return text, rows


def _write_docx(path: Path, title: str, text: str, rows: list[list[str]]):
    doc = Document()
    doc.add_heading(title, level=1)
    for line in text.split("\n"):
        doc.add_paragraph(line)
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            table.cell(r_idx, c_idx).text = str(val)
    doc.save(path)


def _write_xlsx(path: Path, text: str, rows: list[list[str]]):
    wb = Workbook()
    ws_data = wb.active
    ws_data.title = "Records"
    for row in rows:
        ws_data.append(row)
    ws_notes = wb.create_sheet("Summary_Notes")
    for line in text.split("\n"):
        ws_notes.append([line])
    wb.save(path)


def _write_pptx(path: Path, title: str, text: str, rows: list[list[str]]):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = title
    slide.placeholders[1].text = text
    prs.save(path)


def _sanitize_latin1(value: str) -> str:
    return (
        value.replace("\u2014", "--")
        .replace("\u2013", "-")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


def _write_pdf(path: Path, title: str, text: str, rows: list[list[str]]):
    clean_title = _sanitize_latin1(title)
    clean_text = _sanitize_latin1(text)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(pdf.epw, 7, f"{clean_title}\n\n{clean_text}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    for row in rows:
        clean_row = _sanitize_latin1(" | ".join(str(x) for x in row))
        pdf.multi_cell(pdf.epw, 6, clean_row, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def generate_synthetic_files(
    records: list,
    labels: list[dict],
    out_dir: Path,
    rng,
    seed: int,
    include_non_breached: int = 100,
) -> list[dict]:
    """Create physical files in out_dir/files/ and return classification ground-truth rows."""
    fake = Faker()
    fake.seed_instance(seed)

    files_dir = out_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    malicious_event_ids = {eid for lbl in labels for eid in lbl["event_ids"]}

    breached_files = {}
    benign_files = {}
    for r in records:
        key = r.ObjectId
        if r.Id in malicious_event_ids:
            breached_files[key] = r
        elif key not in breached_files and len(benign_files) < include_non_breached:
            benign_files[key] = r

    target_records = [(r, True) for r in breached_files.values()] + [
        (r, False) for r in benign_files.values()
    ]

    manifest = []
    used_names = set()

    for idx, (rec, is_breached) in enumerate(target_records):
        base_name = rec.SourceFileName
        disk_name = base_name if base_name not in used_names else f"{idx:04d}_{base_name}"
        used_names.add(disk_name)

        ext = disk_name.rsplit(".", 1)[-1].lower()
        file_path = files_dir / disk_name

        edge_roll = float(rng.random())
        if edge_roll < 0.05:
            tier = "Internal"
            edge_case = "ssn_lookalike"
        elif edge_roll < 0.10:
            tier = "Confidential"
            edge_case = "blinded_data"
        else:
            tier = str(rng.choice(TIERS, p=TIER_WEIGHTS))
            edge_case = "unblinded_or_restricted" if tier == "Restricted" else "none"

        text, rows = _build_content(tier, edge_case, fake, rng)

        if ext == "docx":
            _write_docx(file_path, disk_name, text, rows)
        elif ext == "xlsx":
            _write_xlsx(file_path, text, rows)
        elif ext == "pptx":
            _write_pptx(file_path, disk_name, text, rows)
        else:
            _write_pdf(file_path, disk_name, text, rows)

        manifest.append({
            "file_name": disk_name,
            "original_source_name": rec.SourceFileName,
            "object_id": rec.ObjectId,
            "relative_path": f"files/{disk_name}",
            "extension": ext,
            "is_breached": is_breached,
            "sensitivity_tier": tier,
            "edge_case_tag": edge_case,
        })

    csv_path = out_dir / "file_classifications.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest[0].keys()))
        writer.writeheader()
        writer.writerows(manifest)

    return manifest