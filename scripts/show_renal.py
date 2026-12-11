import json

d = json.load(open("results/renal_avant/hybrid_retrieval_evaluation.json", encoding="utf-8"))
chunks = {}
for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8"):
    c = json.loads(l)
    chunks[c["retrieval_chunk_id"]] = c

for q in d["questions"]:
    print("\n", q["question_id"], q["question"])
    for e in q["expected_retrieval_chunk_ids"]:
        print("  ATTENDU:", chunks[e]["text"][:250])
    for m in ("bm25", "semantic", "hybrid"):
        print(f"  {m}:")
        for r in q[m]["top_results"]:
            print("     ", r["retrieval_chunk_id"][-28:], "|", chunks[r["retrieval_chunk_id"]]["text"][:90].replace("\n", " "))