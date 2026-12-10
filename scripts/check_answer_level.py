import json
import sys

RES = sys.argv[1]

# قواعد يدوية: كلمات لازم تكون كلها في نص أحد chunks top-3
RULES = {
    "Q03": ["15 ans"],
    "Q05": ["réservé", "adulte"],
}

chunks = {}
for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8"):
    c = json.loads(l)
    chunks[c["retrieval_chunk_id"]] = c["text"].lower().replace("’", "'")

d = json.load(open(RES, encoding="utf-8"))
for q in d["questions"]:
    qid = q["question_id"]
    if qid not in RULES:
        continue
    for m in ("bm25", "semantic", "hybrid"):
        hit = None
        for r in q[m]["top_results"]:
            t = chunks[r["retrieval_chunk_id"]]
            if all(k in t for k in RULES[qid]):
                hit = r["rank"]
                break
        print(f"{qid} [{m}] réponse dans top-3 : {'rang ' + str(hit) if hit else 'non'}")