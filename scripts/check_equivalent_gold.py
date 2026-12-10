import json
import sys

RES = sys.argv[1] if len(sys.argv) > 1 else "results/gold2_apres/hybrid_retrieval_evaluation.json"

def norm(t):
    return " ".join(t.lower().replace("’", "'").split())

chunks = {}
for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8"):
    c = json.loads(l)
    chunks[c["retrieval_chunk_id"]] = norm(c["text"])

d = json.load(open(RES, encoding="utf-8"))
found = False
for q in d["questions"]:
    expected = set(q["expected_retrieval_chunk_ids"])
    exp_texts = {chunks[e] for e in expected}
    for m in ("bm25", "semantic", "hybrid"):
        for r in q[m]["top_results"]:
            cid = r["retrieval_chunk_id"]
            if cid not in expected and chunks[cid] in exp_texts:
                found = True
                print(f'{q["question_id"]} [{m}] rang {r["rank"]}: texte identique à un gold -> {cid}')
if not found:
    print("Aucun doublon de texte détecté parmi les top-3.")
