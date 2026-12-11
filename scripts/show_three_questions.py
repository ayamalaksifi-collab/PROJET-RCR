import json

path = "results/gold2_multi_q05/hybrid_retrieval_evaluation.json"

with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)

for q in data["questions"]:
    if q["question_id"] in ["Q03", "Q05", "Q16"]:
        print("\n==========", q["question_id"], "==========")
        print("QUESTION:", q.get("question"))
        print("EXPECTED:", q.get("expected_retrieval_chunk_ids"))
        print("RESULTS:")
        print(json.dumps(q, ensure_ascii=False, indent=2))