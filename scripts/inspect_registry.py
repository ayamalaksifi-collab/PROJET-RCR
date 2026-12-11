import json
from collections import Counter

reg = json.load(open("data/sources/source_registry.json", encoding="utf-8"))
rows = reg if isinstance(reg, list) else next(v for v in reg.values() if isinstance(v, list))

tot_decl = tot_files = 0
for r in rows:
    files = r.get("files") or []
    n = len(files) if isinstance(files, list) else 0
    tot_decl += r.get("document_count") or 0
    tot_files += n
    print(f'{r["source_id"]} | rang {r["authority_rank"]} | {r["country"]} | {r["access_method"]} | '
          f'{r["automation_status"]} | {r["collection_status"]} | doc_count={r["document_count"]} | files={n}')
    print("     ", r["name"], "|", r["url"])
    if r.get("issues"):
        print("      issues:", str(r["issues"])[:200])
print("\nTOTAL document_count déclaré:", tot_decl, "| TOTAL fichiers listés:", tot_files)

for r in rows:
    f = r.get("files")
    if f and isinstance(f, list):
        print("\nClés d'un fichier:", list(f[0].keys()))
        print(json.dumps(f[0], ensure_ascii=False)[:500])
        break

docs = {}
for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8"):
    c = json.loads(l)
    docs[c["source_document_id"]] = (c["source_type"], c["standardized_dci"])
print("\nDocuments distincts dans l'index:", len(docs))
print("Par type:", dict(Counter(t for t, _ in docs.values())))