
import json
import csv
import os
import re

INPUT = "data/indexes/clinical_embedding_metadata.jsonl"
OUTPUT = "results/unknown_document_types_analysis.csv"

documents = {}

with open(INPUT, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        item = json.loads(line)
        doc_id = item.get("source_document_id")

        if not doc_id or doc_id in documents:
            continue

        if item.get("source_type") != "unknown_document_type":
            continue

        text = item.get("text", "")
        source_text = item.get("source_text", "")
        filename = os.path.basename(item.get("source_pdf", ""))

        sample = (filename + " " + text).lower()

        if "résumé des caractéristiques du produit" in sample or "summary of product characteristics" in sample:
            proposed = "rcp"
        elif "notice patient" in sample or "package leaflet" in sample or "patient information leaflet" in sample:
            proposed = "patient_leaflet"
        elif "label" in filename.lower() or "usp" in filename.lower():
            proposed = "label_or_us_document"
        elif "fiche info" in filename.lower() or "fiche d'information" in sample:
            proposed = "information_sheet"
        else:
            proposed = "manual_review"

        documents[doc_id] = {
            "source_document_id": doc_id,
            "dci": item.get("standardized_dci", ""),
            "filename": filename,
            "source_text": source_text,
            "current_type": "unknown_document_type",
            "proposed_type": proposed,
            "verification_status": "TO_VERIFY",
            "text_sample": re.sub(r"\s+", " ", text)[:500]
        }

os.makedirs("results", exist_ok=True)

columns = list(next(iter(documents.values())).keys()) if documents else []

with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(documents.values())

from collections import Counter

print("Unknown documents analyzed:", len(documents))
print("\nProposed types:")
for name, count in Counter(
    d["proposed_type"] for d in documents.values()
).items():
    print(name, ":", count)

print("\nAll proposals remain TO_VERIFY.")
print("CSV created:", OUTPUT)
