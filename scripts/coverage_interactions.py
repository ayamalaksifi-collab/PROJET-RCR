import json
from collections import Counter

edges = [json.loads(l) for l in open("data/knowledge_graph/edges.jsonl", encoding="utf-8") if l.strip()]
meds = json.load(open("data/processed/medicines_cleaned.json", encoding="utf-8"))["records"]

c = Counter(e["subject_id"] for e in edges if e["predicate"] == "interacts_with")
zero = [(m["medicine_id"], m["standardized_dci"]) for m in meds if f"med:{m['medicine_id']}" not in c]
print("Médicaments :", len(meds))
print("Avec au moins une relation interacts_with :", len(meds) - len(zero))
print("Sans aucune relation interacts_with :", len(zero))
for x in zero:
    print("  ", x)