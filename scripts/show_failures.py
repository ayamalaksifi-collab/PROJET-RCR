import json

d = json.load(open("results/hybrid_retrieval_evaluation.json", encoding="utf-8"))
for q in d["questions"]:
    if q["question_id"] in ("Q02", "Q03", "Q05", "Q10", "Q16"):
        print("\n", q["question_id"], q["question"])
        print("  ATTENDU :", q["expected_retrieval_chunk_ids"])
        for m in ("bm25", "semantic", "hybrid"):
            print(f"  {m}:", [r["retrieval_chunk_id"][-25:] for r in q[m]["top_results"]])