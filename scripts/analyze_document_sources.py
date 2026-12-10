
import json
from collections import defaultdict, Counter

path = "data/indexes/clinical_embedding_metadata.jsonl"

documents = {}

with open(path, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        item = json.loads(line)
        doc_id = item.get("source_document_id")

        if doc_id and doc_id not in documents:
            documents[doc_id] = item

print("TOTAL DOCUMENTS:", len(documents))

print("\n========== BY AUTHORITY ==========")

authority_groups = defaultdict(list)

for doc_id, item in documents.items():
    authority = item.get("authority") or "MISSING"
    authority_groups[authority].append(item)

for authority, items in authority_groups.items():
    print(f"\n{authority}: {len(items)} documents")

    for item in items[:3]:
        print("  DCI:", item.get("standardized_dci"))
        print("  TYPE:", item.get("source_type"))
        print("  PDF:", item.get("source_pdf"))

print("\n========== BY SOURCE TYPE ==========")

types = Counter(
    item.get("source_type", "MISSING")
    for item in documents.values()
)

for name, count in types.items():
    print(name, ":", count)

print("\n========== ANALYSIS COMPLETE ==========")
