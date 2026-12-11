import json

path = "data/indexes/clinical_embedding_metadata.jsonl"

with open(path, encoding="utf-8") as f:
    for line in f:
        if line.strip():
            item = json.loads(line)

            print("=== METADATA KEYS ===")
            print(list(item.keys()))

            print("\n=== FIRST DOCUMENT ===")
            for key, value in item.items():
                print(f"{key}: {value}")

            break