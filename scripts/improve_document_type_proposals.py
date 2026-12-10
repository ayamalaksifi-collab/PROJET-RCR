

import csv
from pathlib import Path

INPUT = Path("results/unknown_document_types_analysis.csv")
OUTPUT = Path("results/improved_document_type_proposals.csv")


def clean(value):
    return str(value or "").strip().lower()


def classify(row):
    name = clean(row.get("filename"))
    name_normalized = name.replace("_", " ").replace("-", " ")
    sample = clean(row.get("text_sample"))

    # RCP
    if (
        "résumé des caractéristiques du produit" in sample
        or "resume des caracteristiques du produit" in sample
        or "type de document: rcp" in sample
        or "type de document : rcp" in sample
    ):
        return "rcp", "RCP evidence in document text"

    # BDPM information sheet
    if (
        "fiche information de la base de données publique" in sample
        or "base de données publique des médicaments" in sample
    ):
        return "information_sheet", "BDPM information sheet evidence"

    # Patient leaflet
    if (
        "notice patient" in name
        or "patient information leaflet" in sample
        or "package leaflet" in sample
    ):
        return "patient_leaflet", "Patient leaflet evidence"

    # US prescribing information:
    # Check content before generic label filename.
    if (
        "highlights of prescribing information" in sample
        or "prescribing information" in name_normalized
        or "prescribing information" in sample
        or "initial u.s. approval" in sample
    ):
        return "us_prescribing_information", "US prescribing information evidence"
    # US drug label: filename suggests label, but content is not conclusive
    if "label_" in name or "label " in name:
        return "us_drug_label", "Label filename; verify original"

    # Rx only alone is not enough to identify the exact document type
    return "manual_review", "Insufficient evidence"


with INPUT.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

if not rows:
    raise ValueError("The input CSV is empty.")

# Remove rows that are not actual documents
valid_rows = []

for row in rows:
    filename = clean(row.get("filename"))
    source_id = clean(row.get("source_document_id"))

    if not filename or not source_id:
        print("Non-document row excluded:", source_id or filename or "(empty)")
        continue

    valid_rows.append(row)

fieldnames = list(rows[0].keys())

for column in [
    "improved_proposed_type",
    "proposal_reason",
    "verification_status"
]:
    if column not in fieldnames:
        fieldnames.append(column)

counts = {}

with OUTPUT.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()

    for row in valid_rows:
        proposed_type, reason = classify(row)

        row["improved_proposed_type"] = proposed_type
        row["proposal_reason"] = reason
        row["verification_status"] = "TO_VERIFY"

        writer.writerow(row)
        counts[proposed_type] = counts.get(proposed_type, 0) + 1

print("Rows in input:", len(rows))
print("Valid documents analyzed:", len(valid_rows))
print("Non-document rows excluded:", len(rows) - len(valid_rows))
print("Improved proposals:")

for doc_type, count in counts.items():
    print(f"  {doc_type}: {count}")

print("All proposals remain TO_VERIFY.")
print("File created:", OUTPUT)
