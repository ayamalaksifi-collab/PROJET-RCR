import json

chunks = [json.loads(l) for l in open("data/indexes/clinical_embedding_metadata.jsonl", encoding="utf-8")]
print("Clés :", list(chunks[0].keys()))

key = next((k for k in ("text", "retrieval_text", "chunk_text", "content") if k in chunks[0]), None)
print("Champ texte utilisé :", key)

L = [len(c[key].split()) for c in chunks]
print("Nb chunks:", len(L))
print("Moyenne mots:", round(sum(L) / len(L), 1))
print("Max:", max(L))
print("Chunks > 100 mots:", sum(l > 100 for l in L))
