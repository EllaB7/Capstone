"""Offline post-breach file triage and evaluation using local Ollama."""
import argparse
import csv
import json
import time
import urllib.request
from pathlib import Path
from typing import Literal

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pydantic import BaseModel
from pypdf import PdfReader

TIERS = ["Public", "Internal", "Confidential", "Restricted"]
TIER_PRIORITY = {"Restricted": 0, "Confidential": 1, "Internal": 2, "Public": 3}

SYSTEM_PROMPT = """You are an offline post-breach digital forensics triage classifier for a Clinical Research Organization (CRO).
Classify the provided document into EXACTLY ONE sensitivity tier based on its content:

1. Public: Press releases, approved public announcements, public trial recruitment flyers.
2. Internal: Routine internal SOPs, meeting notes, IT/HR admin updates, or logistics/supply tracking memos (including 9-digit pallet/batch tracking IDs formatted like XXX-XX-XXXX that do NOT belong to a person).
3. Confidential: Standard employee rosters/contact details, vendor NDAs, or BLINDED/pseudonymized clinical trial data (where Subject IDs are coded and treatment arms are marked BLINDED with no patient names).
4. Restricted: UNBLINDED clinical trial data linking patient identity/PHI to treatment arm, patient safety/Serious Adverse Event (SAE) records with PHI/SSN, Mergers & Acquisitions (M&A) valuation/term sheets, privileged HR/legal compliance investigations, or credentials/API keys.

RECALL-FIRST RULE: False negatives on Restricted records cause severe regulatory exposure. If a document shows ANY indicator of unblinded trial allocation, patient PHI/medical diagnosis, M&A activity, or legal/HR investigation, classify it as Restricted.
Provide a concise 1-sentence rationale citing the specific evidence in the text."""


class TriageDecision(BaseModel):
    predicted_tier: Literal["Public", "Internal", "Confidential", "Restricted"]
    confidence: Literal["High", "Medium", "Low"]
    rationale: str


def extract_text(file_path: Path, max_chars: int = 4000) -> str:
    """Extract plain text from .docx, .xlsx, .pptx, or .pdf locally."""
    ext = file_path.suffix.lower()
    parts = []

    if ext == ".docx":
        doc = Document(file_path)
        for p in doc.paragraphs:
            if p.text.strip():
                parts.append(p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))

    elif ext == ".xlsx":
        wb = load_workbook(file_path, data_only=True)
        for sheet in wb.sheetnames:
            ws = wb[sheet]
            parts.append(f"[Sheet: {sheet}]")
            for row in ws.iter_rows(values_only=True):
                vals = [str(v) for v in row if v is not None]
                if vals:
                    parts.append(" | ".join(vals))

    elif ext == ".pptx":
        prs = Presentation(file_path)
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text.strip():
                    parts.append(shape.text.strip())

    elif ext == ".pdf":
        reader = PdfReader(str(file_path))
        for page in reader.pages:
            txt = page.extract_text()
            if txt:
                parts.append(txt.strip())

    combined = "\n".join(parts)
    return combined[:max_chars]


def classify_with_ollama(
    file_name: str, content: str, model: str, endpoint: str
) -> TriageDecision:
    """Call local Ollama /api/chat with Pydantic JSON schema enforcement and temperature=0."""
    payload = {
        "model": model,
        "stream": False,
        "format": TriageDecision.model_json_schema(),
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Filename: {file_name}\n\nDocument Content:\n{content}",
            },
        ],
    }
    req = urllib.request.Request(
        f"{endpoint.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    raw_json = body["message"]["content"]
    return TriageDecision.model_validate_json(raw_json)


def compute_metrics(rows: list[dict], elapsed_sec: float, model: str) -> dict:
    """Compute 4x4 confusion matrix, per-tier Precision/Recall/F1, edge-case accuracy, and speedup."""
    matrix = {t: {p: 0 for p in TIERS} for t in TIERS}
    edge_stats = {}

    for r in rows:
        truth = r["true_tier"]
        pred = r["predicted_tier"]
        matrix[truth][pred] += 1

        tag = r["edge_case_tag"]
        if tag not in edge_stats:
            edge_stats[tag] = {"total": 0, "correct": 0}
        edge_stats[tag]["total"] += 1
        if truth == pred:
            edge_stats[tag]["correct"] += 1

    per_tier = {}
    for t in TIERS:
        tp = matrix[t][t]
        fp = sum(matrix[other][t] for other in TIERS if other != t)
        fn = sum(matrix[t][other] for other in TIERS if other != t)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        per_tier[t] = {
            "support": tp + fn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    total = len(rows)
    correct = sum(matrix[t][t] for t in TIERS)
    overall_acc = correct / total if total > 0 else 0.0

    for tag, st in edge_stats.items():
        st["accuracy"] = round(st["correct"] / st["total"], 4) if st["total"] > 0 else 0.0

    files_per_hour = (total / elapsed_sec) * 3600 if elapsed_sec > 0 else 0.0
    human_hours_est = total / 2.5
    model_hours = elapsed_sec / 3600

    return {
        "model": model,
        "total_files_evaluated": total,
        "overall_accuracy": round(overall_acc, 4),
        "restricted_recall_target_met": per_tier["Restricted"]["recall"] >= 0.95,
        "per_tier_metrics": per_tier,
        "confusion_matrix": matrix,
        "edge_case_breakdown": edge_stats,
        "runtime_benchmark": {
            "total_seconds": round(elapsed_sec, 2),
            "avg_seconds_per_file": round(elapsed_sec / total, 3) if total > 0 else 0.0,
            "throughput_files_per_hour": round(files_per_hour, 1),
            "human_baseline_hours_at_2_5_fph": round(human_hours_est, 1),
            "speedup_factor_vs_human": round(human_hours_est / model_hours, 1) if model_hours > 0 else 0.0,
        },
    }


def main():
    p = argparse.ArgumentParser(
        description="Run local Ollama post-breach triage on active data/ or an archived seed folder."
    )
    p.add_argument(
        "--target",
        default="data",
        help="Run directory containing files/ and file_classifications.csv (e.g. data or data/archive/seed_1)",
    )
    p.add_argument("--model", default="qwen2.5:7b", help="Local Ollama model name (default: qwen2.5:7b)")
    p.add_argument("--endpoint", default="http://localhost:11434", help="Ollama server URL")
    p.add_argument("--all-files", action="store_true", help="Evaluate non-breached background files too")
    p.add_argument("--limit", type=int, default=0, help="Optional limit on number of files for quick smoke testing")
    args = p.parse_args()

    target_dir = Path(args.target)
    csv_path = target_dir / "file_classifications.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Could not find {csv_path}. Verify --target path.")

    with open(csv_path, "r", encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))

    if not args.all_files:
        manifest = [row for row in manifest if row["is_breached"] == "True"]

    if args.limit > 0:
        manifest = manifest[: args.limit]

    results_dir = target_dir / "results"
    results_dir.mkdir(exist_ok=True)
    safe_model_tag = args.model.replace(":", "_").replace("/", "_")

    print(f"Starting offline triage on {len(manifest)} files in '{target_dir}' using {args.model}...")
    t0 = time.perf_counter()
    predictions = []

    for idx, row in enumerate(manifest, start=1):
        file_path = target_dir / row["relative_path"]
        content = extract_text(file_path)
        decision = classify_with_ollama(row["file_name"], content, args.model, args.endpoint)

        predictions.append({
            "priority_rank": TIER_PRIORITY[decision.predicted_tier],
            "file_name": row["file_name"],
            "extension": row["extension"],
            "is_breached": row["is_breached"],
            "true_tier": row["sensitivity_tier"],
            "predicted_tier": decision.predicted_tier,
            "is_correct": row["sensitivity_tier"] == decision.predicted_tier,
            "confidence": decision.confidence,
            "edge_case_tag": row["edge_case_tag"],
            "rationale": decision.rationale,
        })

        if idx % 50 == 0 or idx == len(manifest):
            elapsed = time.perf_counter() - t0
            print(f"  Processed {idx}/{len(manifest)} files ({elapsed:.1f}s elapsed)...")

    elapsed_total = time.perf_counter() - t0
    metrics = compute_metrics(predictions, elapsed_total, args.model)

    predictions.sort(key=lambda r: (r["priority_rank"], r["file_name"]))

    pred_csv = results_dir / f"triage_predictions_{safe_model_tag}.csv"
    with open(pred_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(predictions[0].keys()))
        writer.writeheader()
        writer.writerows(predictions)

    metrics_json = results_dir / f"triage_metrics_{safe_model_tag}.json"
    with open(metrics_json, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    rt = metrics["runtime_benchmark"]
    rest = metrics["per_tier_metrics"]["Restricted"]
    print("\n=== TRIAGE COMPLETE ===")
    print(f"Model:                {args.model}")
    print(f"Saved queue & metrics -> {results_dir}/")
    print(f"Overall Accuracy:     {metrics['overall_accuracy'] * 100:.2f}%")
    print(f"Restricted Recall:    {rest['recall'] * 100:.2f}% (Target >= 95.0%: {metrics['restricted_recall_target_met']})")
    print(f"Restricted Precision: {rest['precision'] * 100:.2f}% | F1: {rest['f1']:.4f}")
    print(f"Throughput:           {rt['throughput_files_per_hour']} files/hr ({rt['speedup_factor_vs_human']}x faster than human baseline)")


if __name__ == "__main__":
    main()