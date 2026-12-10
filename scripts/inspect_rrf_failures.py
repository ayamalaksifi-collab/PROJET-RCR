
import json

path = "results/diagnostic_q03_top50/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    if q["question_id"] not in ["Q03", "Q05"]:
        continue

    expected = q["expected_retrieval_chunk_ids"]

    print("\n" + "=" * 75)
    print(q["question_id"], "-", q["question"])

    for method in ["bm25", "semantic", "hybrid"]:
        results = q.get(method, {}).get("top_results", [])

        print("\n", method.upper())

        for r in results[:5]:
            print(
                "rank:", r.get("rank"),
                "| chunk:", r.get("retrieval_chunk_id"),
                "| BM25:", r.get("bm25_rank"),
                "| Semantic:", r.get("semantic_rank"),
                "| RRF:", r.get("rrf_score"),
                "| text:", (r.get("text") or "")[:150]
            )

        if method == "hybrid":
            for r in results:
                if r.get("retrieval_chunk_id") in expected:
                    print("\nEXPECTED CHUNK:")
                    print(json.dumps(r, ensure_ascii=False, indent=2))
