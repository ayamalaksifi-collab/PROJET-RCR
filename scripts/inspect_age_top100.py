
import json

path = "results/diagnostic_age_top100/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

targets = {
    "Q03": "RET-RCP-M005-NAPROXENE_SODIQUE_ARROW_550_MG_COMPR-d417fa88f4-008-01-03",
    "Q05": "RET-RCP-M006-ACIDE_ACETYLSALICYLIQUE_PANPHARMA_1_-6179067e9f-007-01-01"
}

for q in data["questions"]:
    qid = q["question_id"]

    if qid not in targets:
        continue

    expected = targets[qid]
    print("\n==========", qid, "==========")

    for method in ["bm25", "semantic", "hybrid"]:
        results = q[method]["top_results"]
        found = False

        for item in results:
            if item["retrieval_chunk_id"] == expected:
                print(
                    method.upper(),
                    "rank =", item["rank"],
                    "BM25 =", item.get("bm25_rank"),
                    "Semantic =", item.get("semantic_rank"),
                    "RRF =", item.get("rrf_score")
                )
                found = True
                break

        if not found:
            print(method.upper(), ": NOT FOUND IN TOP 100")
