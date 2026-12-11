
import json

path = "results/gold2_apres/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    if q["question_id"] not in ["Q03", "Q05"]:
        continue

    print("\n" + "=" * 70)
    print("QUESTION:", q["question_id"])
    print(q["question"])
    print("EXPECTED:", q["expected_retrieval_chunk_ids"])

    for method in ["bm25", "semantic", "hybrid"]:
        print("\n---", method.upper(), "---")
        results = q.get(method, {}).get("top_results", [])

        if not results:
            print("No results")
            continue

        for r in results:
            print(
                "rank:", r.get("rank"),
                "| medicine:", r.get("medicine_id"),
                "| section:", r.get("section"),
                "| page:", r.get("page_start"),
                "| chunk:", r.get("retrieval_chunk_id"),
                "| bm25_rank:", r.get("bm25_rank"),
                "| semantic_rank:", r.get("semantic_rank"),
                "| text:", (r.get("text") or "")[:250]
            )
