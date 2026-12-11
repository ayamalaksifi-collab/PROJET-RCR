
import json

path = "results/diagnostic_candidate100/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    if q["question_id"] not in ["Q03", "Q05"]:
        continue

    print("\n" + "=" * 70)
    print(q["question_id"], q["question"])

    for method in ["bm25", "semantic", "hybrid"]:
        results = q[method]["top_results"]
        expected = q["expected_retrieval_chunk_ids"]

        print("\n", method.upper())

        for r in results[:5]:
            print(
                "Rank:", r["rank"],
                "| BM25:", r.get("bm25_rank"),
                "| Semantic:", r.get("semantic_rank"),
                "| RRF:", r.get("rrf_score"),
                "| Chunk:", r["retrieval_chunk_id"]
            )

        for r in results:
            if r["retrieval_chunk_id"] in expected:
                print(
                    "EXPECTED CHUNK:",
                    "Rank =", r["rank"],
                    "| BM25 =", r.get("bm25_rank"),
                    "| Semantic =", r.get("semantic_rank"),
                    "| RRF =", r.get("rrf_score")
                )
