
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

current = read_jsonl(ROOT / "data/processed/retrieval_chunks.jsonl")
semantic = read_jsonl(ROOT / "data/indexes/clinical_embedding_metadata.jsonl")

bm25 = json.loads(
    (ROOT / "data/indexes/clinical_bm25_index.json").read_text(encoding="utf-8")
)

questions = json.loads(
    (ROOT / "evaluation_questions.json").read_text(encoding="utf-8")
)

current_ids = [x["retrieval_chunk_id"] for x in current]
semantic_ids = [x["retrieval_chunk_id"] for x in semantic]
bm25_ids = bm25["document_ids"]

print("=== COUNTS ===")
print("Current chunks:", len(current))
print("Semantic metadata:", len(semantic))
print("BM25 documents:", bm25["document_count"])

print("\n=== ID ORDER CONSISTENCY ===")
print("Current == Semantic:", current_ids == semantic_ids)
print("Semantic == BM25:", semantic_ids == bm25_ids)

current_by_id = {x["retrieval_chunk_id"]: x for x in current}
semantic_by_id = {x["retrieval_chunk_id"]: x for x in semantic}

common_ids = set(current_by_id) & set(semantic_by_id)

text_differences = [
    chunk_id for chunk_id in common_ids
    if current_by_id[chunk_id].get("embedding_text")
    != semantic_by_id[chunk_id].get("embedding_text")
]

medicine_differences = [
    chunk_id for chunk_id in common_ids
    if current_by_id[chunk_id].get("medicine_id")
    != semantic_by_id[chunk_id].get("medicine_id")
]

print("\n=== CONTENT CONSISTENCY ===")
print("Common IDs:", len(common_ids))
print("Different embedding_text:", len(text_differences))
print("Different medicine_id:", len(medicine_differences))

if text_differences:
    print("\nFirst 5 text differences:")
    for chunk_id in text_differences[:5]:
        print("\nID:", chunk_id)
        print("CURRENT:", current_by_id[chunk_id].get("embedding_text", "")[:250])
        print("INDEXED:", semantic_by_id[chunk_id].get("embedding_text", "")[:250])

print("\n=== QUESTION MEDICINE FILTERS ===")
for q in questions:
    print(
        q["question_id"],
        "| medicine_id =", q.get("medicine_id"),
        "| expected IDs =", len(q["expected_retrieval_chunk_ids"])
    )
