
import json

path = "results/diagnostic_age_weight2_top3/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    if q["question_id"] not in ["Q03", "Q05"]:
        continue

    print("\n==========", q["question_id"], "==========")

    for method in ["bm25", "semantic", "hybrid"]:
        print("\nMETHOD:", method.upper())

        for item in q[method]["top_results"]:
            print(
                "Rank:", item["rank"],
                "| BM25:", item.get("bm25_rank"),
                "| Semantic:", item.get("semantic_rank"),
                "| RRF:", item.get("rrf_score"),
                "| ID:", item["retrieval_chunk_id"]
            )
