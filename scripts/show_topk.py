import json
import sys

RES = sys.argv[1]
QID = sys.argv[2]

chunks = {}
for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8"):
    c = json.loads(l)
    chunks[c["retrieval_chunk_id"]] = c

d = json.load(open(RES, encoding="utf-8"))
for q in d["questions"]:
    if q["question_id"] == QID:
        print(q["question"])
        for e in q["expected_retrieval_chunk_ids"]:
            print("\nATTENDU:", chunks[e]["section"], "|", chunks[e]["text"][:300])
        for m in ("hybrid",):
            for r in q[m]["top_results"]:
                c = chunks[r["retrieval_chunk_id"]]
                print(f'\n{m} rang {r["rank"]} | {c["source_document_id"][-25:]} | {c["section"]}')
                print("   ", c["text"][:300].replace("\n", " "))