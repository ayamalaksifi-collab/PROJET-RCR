

import json

path = "data/indexes/clinical_embedding_metadata.jsonl"

ids = [
    "RET-RCP-M005-NAPROXENE_SODIQUE_ARROW_550_MG_COMPR-d417fa88f4-008-01-03",
    "RET-RCP-M006-ACIDE_ACETYLSALICYLIQUE_PANPHARMA_1_-6179067e9f-007-01-01"
]

found = set()

with open(path, encoding="utf-8") as f:
    for line in f:
        d = json.loads(line)
        chunk_id = d.get("retrieval_chunk_id", "")

        if chunk_id in ids:
            found.add(chunk_id)
            print("\nQUESTION CHUNK FOUND")
            print("ID:", chunk_id)
            print("Parent:", d.get("parent_passage_id"))
            print("Section:", d.get("section"))
            print("Pages:", d.get("page_start"), "-", d.get("page_end"))
            print("Text:")
            print(d.get("text", ""))
            print("=" * 70)

print("\nSUMMARY")
print("Found:", len(found), "/ 2")
print("Missing IDs:", set(ids) - found)
