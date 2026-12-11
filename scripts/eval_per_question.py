import json
import pandas as pd

# 1) بدّل هذا السطر باسم الملف اللي فيه الدوال ديالك
from retrieval import bm25_search, semantic_search, hybrid_search

K, MAX_RANK = 3, 10

with open("evaluation_questions_q01-q25 (2).json", encoding="utf-8") as f:
    questions = json.load(f)

def rank_of(results, gold_ids):
    """رتبة أول chunk صحيح (1-based) ولا None"""
    for i, r in enumerate(results[:MAX_RANK], start=1):
        if r["chunk_id"] in gold_ids:   # بدّل "chunk_id" إذا نظامك يستعمل مفتاح آخر
            return i
    return None

rows = []
for q in questions:
    gold = set(q["expected_retrieval_chunk_ids"])
    rows.append({
        "id": q["question_id"],
        "category": q["category"],
        "style": q["question_style"],
        "dci": q["standardized_dci"],
        "verified": q["review_status"],
        "rank_bm25":   rank_of(bm25_search(q["question"]), gold),
        "rank_sem":    rank_of(semantic_search(q["question"]), gold),
        "rank_hybrid": rank_of(hybrid_search(q["question"]), gold),
    })

df = pd.DataFrame(rows)
for m in ["bm25", "sem", "hybrid"]:
    df[f"hit3_{m}"] = df[f"rank_{m}"].apply(lambda r: r is not None and r <= K)
    df[f"rr_{m}"]   = df[f"rank_{m}"].apply(lambda r: 1/r if r is not None and r <= K else 0)

df.to_csv("per_question_results.csv", index=False)
df[~df["hit3_hybrid"]].to_csv("hybrid_failures.csv", index=False)

hits = ["hit3_bm25", "hit3_sem", "hit3_hybrid"]
print(df[hits].sum())                                   # المتوقع: 19 / 15 / 20
print(df[["rr_bm25", "rr_sem", "rr_hybrid"]].mean())    # MRR@3
print(df.groupby("category")[hits].sum())               # حسب النوع
print(df.groupby("style")[hits].sum())                  # lexical / paraphrased / direct