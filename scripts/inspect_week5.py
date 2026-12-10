import csv
import json
from collections import Counter

# ---------- 1) سجل المصادر ----------
reg = json.load(open("data/sources/source_registry.json", encoding="utf-8"))
rows = reg if isinstance(reg, list) else next(v for v in reg.values() if isinstance(v, list))
print("=== SOURCE REGISTRY ===")
print("Nb lignes:", len(rows))
print("Champs:", list(rows[0].keys()))
print("Exemple:", json.dumps(rows[0], ensure_ascii=False)[:600])

for key in rows[0].keys():
    vals = [r.get(key) for r in rows]
    empty = sum(1 for v in vals if v in (None, "", [], "to_be_verified", "to_be_verified_from_source_registry"))
    distinct = len(set(map(str, vals)))
    print(f"  {key:28s} vides/à vérifier: {empty:4d} | valeurs distinctes: {distinct}")

# ---------- 2) فحص الـ 30 علاقة ----------
print("\n=== MANUAL AUDIT CSV ===")
with open("results/knowledge_graph_manual_audit.csv", encoding="utf-8-sig") as f:
    audit = list(csv.DictReader(f))
print("Nb lignes:", len(audit))
print("Colonnes:", list(audit[0].keys()))
for col in audit[0].keys():
    c = Counter(r[col] for r in audit)
    if len(c) <= 6:
        print(f"  {col}: {dict(c)}")