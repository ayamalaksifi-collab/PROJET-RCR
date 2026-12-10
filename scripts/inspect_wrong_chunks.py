

import json

path = "results/diagnostic_age_weight2_top3/hybrid_retrieval_evaluation.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    qid = q["question_id"]

    if qid not in ["Q03", "Q05"]:
        continue

    print("\n==========", qid, "==========")

    methods = ["bm25", "semantic", "hybrid"]

    for method in methods:
        print("\n---", method.upper(), "---")

        for item in q[method]["top_results"]:
            print("\nID:", item.get("retrieval_chunk_id"))

            for key, value in item.items():
                if any(word in key.lower() for word in [
                    "text", "content", "section", "source", "title"
                ]):
                    print(key, ":", str(value)[:1500])
