
import json
import csv
import os
from collections import Counter

INPUT = "data/indexes/clinical_embedding_metadata.jsonl"
OUTPUT = "results/document_sources_to_verify.csv"

def detect_source(pdf_path):
    path = pdf_path.lower()

    if "dailymed" in path or "daily med" in path:
        return "SRC_DAILYMED", "Filename mentions DailyMed"

    if "anpp" in path:
        return "SRC_ANPP", "Filename mentions ANPP"

    if "ansm" in path or "thesaurus" in path:
        return "SRC003", "Filename mentions ANSM or Thesaurus"

    if "afssaps" in path:
        return "SRC005", "Filename mentions AFSSAPS"

    if "bdpm" in path:
        return "SRC_BDPM", "Filename mentions BDPM"

    if "nomenclature" in path:
        return "SRC001", "Filename mentions nomenclature"

    return "", "Source not identifiable from filename/path"

documents = {}

with open(INPUT, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        item = json.loads(line)
        doc_id = item.get("source_document_id")

        if not doc_id:
            continue

        if doc_id not in documents:
            pdf = item.get("source_pdf", "")
            candidate, reason = detect_source(pdf)

            documents[doc_id] = {
                "source_document_id": doc_id,
                "dci": item.get("standardized_dci", ""),
                "source_type": item.get("source_type", ""),
                "source_pdf": pdf,
                "filename": os.path.basename(pdf),
                "candidate_source_id": candidate,
                "detection_reason": reason,
                "verification_status": "TO_VERIFY"
            }

os.makedirs("results", exist_ok=True)

columns = [
    "source_document_id",
    "dci",
    "source_type",
    "source_pdf",
    "filename",
    "candidate_source_id",
    "detection_reason",
    "verification_status"
]

with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(documents.values())

counts = Counter(
    d["candidate_source_id"] or "UNKNOWN"
    for d in documents.values()
)

print("Documents analyzed:", len(documents))
print("\nProposed sources:")
for source, count in counts.items():
    print(source, ":", count)

print("\nAll documents remain TO_VERIFY.")
print("CSV created:", OUTPUT)
