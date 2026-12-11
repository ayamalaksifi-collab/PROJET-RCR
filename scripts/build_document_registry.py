
import json
import csv
import os
from collections import Counter

METADATA = "data/indexes/clinical_embedding_metadata.jsonl"
OUTPUT = "results/registre_documents.csv"

documents = {}

with open(METADATA, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        item = json.loads(line)
        doc_id = item.get("source_document_id")

        if not doc_id:
            continue

        if doc_id not in documents:
            documents[doc_id] = {
                "source_document_id": doc_id,
                "dci": item.get("standardized_dci", ""),
                "source_type": item.get("source_type", ""),
                "source_pdf": item.get("source_pdf", ""),
                "source_text": item.get("source_text", ""),
                "source_id": item.get("source_id", ""),
                "country": item.get("country", ""),
                "url": item.get("url", ""),
                "publication_date": item.get("publication_date", ""),
                "access_method": item.get("access_method", ""),
                "authority": item.get("authority", ""),
                "verification_status": item.get(
                    "verification_status", ""
                )
            }

os.makedirs("results", exist_ok=True)

columns = [
    "source_document_id",
    "dci",
    "source_type",
    "source_pdf",
    "source_text",
    "source_id",
    "country",
    "url",
    "publication_date",
    "access_method",
    "authority",
    "verification_status"
]

with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(documents.values())

print("Documents distincts:", len(documents))
print("Par type:", dict(Counter(
    d["source_type"] for d in documents.values()
)))

print("Sans source_pdf:", sum(
    not d["source_pdf"] for d in documents.values()
))

print("Sans source_id:", sum(
    not d["source_id"] for d in documents.values()
))

print("Fichier créé:", OUTPUT)
