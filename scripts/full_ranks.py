import json
import sys

import numpy as np
from sentence_transformers import SentenceTransformer

import evaluate_hybrid as eh

QIDS = sys.argv[1].split(",")                 # مثال: Q03,Q05,Q16
QFILE = sys.argv[2]                           # ملف الأسئلة
EXPAND = "--expand" in sys.argv
K = 200

chunks = eh.read_jsonl(eh.INDEX_DIR / "clinical_embedding_metadata.jsonl")
vectors = np.load(eh.INDEX_DIR / "clinical_embeddings.npy", mmap_mode="r")
bm25_index = json.loads((eh.INDEX_DIR / "clinical_bm25_index.json").read_text(encoding="utf-8"))
bm25_module = eh.load_module("bm25", eh.PROJECT_DIR / "scripts" / "build_bm25_index.py")
sem_module = eh.load_module("sem", eh.PROJECT_DIR / "scripts" / "build_semantic_index.py")
model = SentenceTransformer(eh.MODEL_NAME, local_files_only=True)

def best_rank(results, expected):
    ranks = [r["rank"] for r in results if r["retrieval_chunk_id"] in expected]
    return min(ranks) if ranks else f">{K}"

for q in json.load(open(QFILE, encoding="utf-8")):
    if q["question_id"] not in QIDS:
        continue
    query = eh.expand_query(q["question"]) if EXPAND else q["question"]
    mid = q.get("medicine_id") or None
    b = bm25_module.query(bm25_index, chunks, query, K, mid)
    s = sem_module.semantic_query(model, vectors, chunks, query, K, mid)
    print(q["question_id"])
    for cid in q["expected_retrieval_chunk_ids"]:
        print(f"   gold ...{cid[-30:]} | BM25 {best_rank(b, {cid})} | Sémantique {best_rank(s, {cid})}")