
import json

with open(
    "results/diagnostic_age_top20/hybrid_retrieval_evaluation.json",
    encoding="utf-8"
) as f:
    data = json.load(f)

targets = {
    "Q03": "RET-RCP-M005-NAPROXENE_SODIQUE_ARROW_550_MG_COMPR-d417fa88f4-008-01-03",
    "Q05": "RET-RCP-M006-ACIDE_ACETYLSALICYLIQUE_PANPHARMA_1_-6179067e9f-007-01-01"
}

for q in data["questions"]:
    qid = q["question_id"]

    if qid not in targets:
        continue

    print("\n==========", qid, "==========")

    for method in ["hybrid"]:
        result = q[method]
        print("\nMETHOD:", method)

        for item in result["top_results"][:20]:
            print(
                item["rank"],
                "BM25:", item.get("bm25_rank"),
                "Semantic:", item.get("semantic_rank"),
                "RRF:", item.get("rrf_score"),
                item["retrieval_chunk_id"]
            )

    print("EXPECTED:", targets[qid])
