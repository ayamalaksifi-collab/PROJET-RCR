import json

chunks = [json.loads(l) for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8")]
T = [c["embedding_token_count"] for c in chunks]
print("Tokens: moyenne", round(sum(T) / len(T), 1), "max", max(T), "> 128:", sum(t > 128 for t in T))

for cid in ("023-01-01", "008-01-01", "008-01-03"):
    for c in chunks:
        if c["retrieval_chunk_id"].endswith(cid) and c["medicine_id"] in ("M002", "M012", "M005"):
            print("\n", c["retrieval_chunk_id"][-40:], "| section:", c["section"])
            print("  TEXT:", c["text"][:300])
            print("  EMBEDDING_TEXT:", c["embedding_text"][:300])