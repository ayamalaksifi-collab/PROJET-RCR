import csv
import json

import numpy as np
from sentence_transformers import SentenceTransformer

import evaluate_hybrid as eh

QFILE = "evaluation_questions_q01-q25_gold2.json"
K = 200

chunks = eh.read_jsonl(eh.INDEX_DIR / "clinical_embedding_metadata.jsonl")
vectors = np.load(eh.INDEX_DIR / "clinical_embeddings.npy", mmap_mode="r")
bm25_index = json.loads((eh.INDEX_DIR / "clinical_bm25_index.json").read_text(encoding="utf-8"))
bm25_module = eh.load_module("bm25", eh.PROJECT_DIR / "scripts" / "build_bm25_index.py")
sem_module = eh.load_module("sem", eh.PROJECT_DIR / "scripts" / "build_semantic_index.py")
model = SentenceTransformer(eh.MODEL_NAME, local_files_only=True)

def best(results, expected):
    r = [x["rank"] for x in results if x["retrieval_chunk_id"] in expected]
    return min(r) if r else f">{K}"

def run(q, expand, w):
    query = eh.expand_query(q["question"]) if expand else q["question"]
    mid = q.get("medicine_id") or None
    exp = set(q["expected_retrieval_chunk_ids"])
    b = bm25_module.query(bm25_index, chunks, query, K, mid)
    s = sem_module.semantic_query(model, vectors, chunks, query, K, mid)
    h = eh.reciprocal_rank_fusion(b, s, 2 * K, bm25_weight=w)
    return best(b, exp), best(s, exp), best(h, exp)

rows = []
for q in json.load(open(QFILE, encoding="utf-8")):
    a = run(q, False, 2.0)   # avant : 2:1, sans expansion
    p = run(q, True, 1.0)    # après : expansion + 1:1
    rows.append({
        "id": q["question_id"], "dci": q["standardized_dci"],
        "categorie": q["category"], "style": q["question_style"],
        "bm25_avant": a[0], "sem_avant": a[1], "hyb_avant": a[2],
        "bm25_apres": p[0], "sem_apres": p[1], "hyb_apres": p[2],
    })

with open("results/tableau_rangs_complets.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

for r in rows:
    print(r["id"], "|", r["bm25_avant"], r["sem_avant"], r["hyb_avant"], "->",
          r["bm25_apres"], r["sem_apres"], r["hyb_apres"])