
import json
from collections import Counter

# Load source registry
path = "data/sources/source_registry.json"

with open(path, encoding="utf-8") as f:
    reg = json.load(f)

rows = reg if isinstance(reg, list) else next(
    v for v in reg.values() if isinstance(v, list)
)

tot_decl = 0
tot_files = 0

print("========== SOURCES REGISTRY ==========\n")

for r in rows:
    files = r.get("files") or []
    n = len(files) if isinstance(files, list) else 0

    tot_decl += r.get("document_count") or 0
    tot_files += n

    print(
        f'{r.get("source_id")} | '
        f'rank={r.get("authority_rank")} | '
        f'{r.get("country")} | '
        f'{r.get("access_method")} | '
        f'{r.get("automation_status")} | '
        f'{r.get("collection_status")} | '
        f'doc_count={r.get("document_count")} | files={n}'
    )

    print("   Name:", r.get("name"))
    print("   URL:", r.get("url"))

    if r.get("issues"):
        print("   Issues:", str(r["issues"])[:300])

print("\n========== TOTALS ==========")
print("TOTAL document_count déclaré:", tot_decl)
print("TOTAL fichiers listés:", tot_files)

# Inspect first registered file
for r in rows:
    files = r.get("files")
    if isinstance(files, list) and files:
        print("\n========== FIRST FILE STRUCTURE ==========")
        print("Clés d'un fichier:", list(files[0].keys()))
        print(json.dumps(files[0], ensure_ascii=False, indent=2))
        break

# Read indexed documents
docs = {}

metadata_path = "data/indexes/clinical_embedding_metadata.jsonl"

with open(metadata_path, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        c = json.loads(line)
        docs[c["source_document_id"]] = (
            c.get("source_type", ""),
            c.get("standardized_dci", "")
        )

print("\n========== INDEX DOCUMENTS ==========")
print("Documents distincts dans l'index:", len(docs))

print(
    "Par type:",
    dict(Counter(t for t, _ in docs.values()))
)

print("\nInspection terminée.")
