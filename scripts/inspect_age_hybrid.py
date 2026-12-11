
import json

path = "results/diagnostic_age_top20/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

target = {
    "Q03": "RET-RCP-M005-NAPROXENE_SODIQUE_ARROW_550_MG_COMPR-d417fa88f4-008-01-03",
    "Q05": "RET-RCP-M006-ACIDE_ACETYLSALICYLIQUE_PANPHARMA_1_-6179067e9f-007-01-01"
}

for question in data["questions"]:
    qid = question["question_id"]

    if qid not in target:
        continue

    print("\n==========", qid, "==========")

    for method in ["semantic", "hybrid"]:
        result = question[method]

        print("\n", method.upper())
        print("Hit:", result["hit_at_k"])
        print("MRR:", result["reciprocal_rank"])

        for item in result["top_results"][:20]:
            print(
                item["rank"],

    print("\nEXPECTED:", target[qid])
