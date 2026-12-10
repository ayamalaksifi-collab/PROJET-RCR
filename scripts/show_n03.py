import json

for l in open("data/processed/clinical_passages.jsonl", encoding="utf-8"):
    p = json.loads(l)
    if p["passage_id"].startswith("RCP-M010-") and p["passage_id"].endswith("010-02"):
        t = p["text"]
        for k in ("warfarine", "antivitamine", "coumarin"):
            i = t.lower().find(k)
            if i >= 0:
                print(k, "->", t[max(0, i - 200):i + 250].replace("\n", " "))