
import csv

INPUT = "results/document_sources_to_verify.csv"

with open(INPUT, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

unknown = [
    row for row in rows
    if not row["candidate_source_id"]
]

print("UNKNOWN DOCUMENTS:", len(unknown))
print("\n========== FIRST 40 UNKNOWN DOCUMENTS ==========\n")

for i, row in enumerate(unknown[:40], 1):
    print(f"{i}. DCI: {row['dci']}")
    print("   TYPE:", row["source_type"])
    print("   FILE:", row["filename"])
    print("   PATH:", row["source_pdf"])
    print()
