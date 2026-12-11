import csv
import json

AVANT = "results/hybrid_retrieval_evaluation.json"   # التشغيل الأول (2:1، بلا توسيع)
APRES = "results/gold2_apres/hybrid_retrieval_evaluation.json"# توسيع + 1:1
QUESTIONS = "evaluation_questions_q01-q25.json"
import os

print("AVANT:", os.path.abspath(AVANT))
print("APRES:", os.path.abspath(APRES))

print("AVANT exists:", os.path.exists(AVANT))
print("APRES exists:", os.path.exists(APRES))
def load(path):
    d = json.load(open(path, encoding="utf-8"))
    return {q["question_id"]: q for q in d["questions"]}

avant, apres = load(AVANT), load(APRES)
print("\n=== QUESTIONS MODIFIED ===")

for qid in sorted(avant):
    changes = []

    for method in ("bm25", "semantic", "hybrid"):
        old = avant[qid][method]["first_relevant_rank"]
        new = apres[qid][method]["first_relevant_rank"]

        if old != new:
            changes.append(f"{method}: {old} -> {new}")

    if changes:
        print(qid, " | ".join(changes))
for name, data in [("AVANT", avant), ("APRES", apres)]:
    print(f"\n--- {name} ---")
    for method in ("bm25", "semantic", "hybrid"):
        count = sum(
            1 for q in data.values()
            if q[method]["first_relevant_rank"]
            and q[method]["first_relevant_rank"] <= 3
        )
        print(method, count, "/25")

    print("Q17:", {
        method: data["Q17"][method]["first_relevant_rank"]
        for method in ("bm25", "semantic", "hybrid")
    })
meta = {q["question_id"]: q for q in json.load(open(QUESTIONS, encoding="utf-8"))}

def rank(q, m):
    r = q[m]["first_relevant_rank"]
    return str(r) if r and r <= 3 else "-"

rows = []
for qid in sorted(meta):
    row = {
        "id": qid,
        "dci": meta[qid]["standardized_dci"],
        "categorie": meta[qid]["category"],
        "style": meta[qid]["question_style"],
        "verifie": "oui" if meta[qid]["review_status"] == "manually_verified" else "non",
    }
    for m in ("bm25", "semantic", "hybrid"):
        row[f"{m}_avant"] = rank(avant[qid], m)
        row[f"{m}_apres"] = rank(apres[qid], m)
    rows.append(row)

with open("results/tableau_par_question.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

# résumé par catégorie et par style (Hit@3 avant -> après)
def summary(key):
    groups = {}
    for r in rows:
        g = groups.setdefault(r[key], {"n": 0})
        g["n"] += 1
        for m in ("bm25", "semantic", "hybrid"):
            g[f"{m}_avant"] = g.get(f"{m}_avant", 0) + (r[f"{m}_avant"] != "-")
            g[f"{m}_apres"] = g.get(f"{m}_apres", 0) + (r[f"{m}_apres"] != "-")
    print(f"\n=== Par {key} (Hit@3 avant -> après) ===")
    for k, g in sorted(groups.items()):
        print(f"{k:22s} n={g['n']:2d} | BM25 {g['bm25_avant']}->{g['bm25_apres']} "
              f"| Sém {g['semantic_avant']}->{g['semantic_apres']} "
              f"| Hybride {g['hybrid_avant']}->{g['hybrid_apres']}")

summary("categorie")
summary("style")

print("\nÉchecs hybride (après):", [r["id"] for r in rows if r["hybrid_apres"] == "-"])
print("Échecs hybride (avant):", [r["id"] for r in rows if r["hybrid_avant"] == "-"])
print("\nSauvegardé: results/tableau_par_question.csv")
