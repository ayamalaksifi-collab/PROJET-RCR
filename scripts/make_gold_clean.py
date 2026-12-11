import json

SRC = "evaluation_questions_q01-q25.json"
OUT = "evaluation_questions_q01-q25_gold2.json"
CUR = "evaluation_questions_q01-q25_gold3.json"

IDS = [
    "RET-RCP-M025-RCP_PANPHARMA_10MG-2717fb836b-007-03-01",
    "RET-RCP-M025-RCP_PANPHARMA_160MG-67e86ea4be-007-03-01",
    "RET-RCP-M025-RCP_PANPHARMA_40MG-d3e9482a13-007-03-01",
    "RET-RCP-M025-RCP_PANPHARMA_80MG-eb1f93e664-007-03-01",
]

orig = json.load(open(SRC, encoding="utf-8"))
cur = {q["question_id"]: q for q in json.load(open(CUR, encoding="utf-8"))}

for q in orig:
    if q["question_id"] == "Q17":
        q["expected_retrieval_chunk_ids"] = IDS
        q["expected_parent_passage_ids"] = [i.replace("RET-", "", 1).rsplit("-", 1)[0] for i in IDS]
    if cur[q["question_id"]]["review_status"] == "manually_verified":
        q["review_status"] = "manually_verified"

json.dump(orig, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

print("Différences de gold (original -> gold2) :")
for q in orig:
    o = next(x for x in json.load(open(SRC, encoding="utf-8")) if x["question_id"] == q["question_id"])
    if o["expected_retrieval_chunk_ids"] != q["expected_retrieval_chunk_ids"]:
        print("  gold modifié :", q["question_id"])

print("\nDifférences (original -> gold3, pour contrôle) :")
for q in json.load(open(SRC, encoding="utf-8")):
    c = cur[q["question_id"]]
    if q["expected_retrieval_chunk_ids"] != c["expected_retrieval_chunk_ids"]:
        print("  gold modifié :", q["question_id"])
    if q["review_status"] != c["review_status"]:
        print("  statut :", q["question_id"], q["review_status"], "->", c["review_status"])