
import json
import importlib.util
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "data" / "indexes"
QUESTIONS = ROOT / "evaluation_questions_q01-q25_gold2.json"
TOP_K = 100

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def expand_query(q):
    synonyms = {
        "adolescent": "enfant de moins de 15 ans",
        "épileptique": "convulsions troubles convulsifs épilepsie",
        "epileptique": "convulsions troubles convulsifs épilepsie",
    }
    low = q.lower()
    extra = [v for k, v in synonyms.items() if k in low]
    return q + " " + " ".join(extra) if extra else q

chunks = [
    json.loads(line)
    for line in (INDEX / "clinical_embedding_metadata.jsonl")
    .read_text(encoding="utf-8").splitlines()
    if line.strip()
]

vectors = np.load(INDEX / "clinical_embeddings.npy", mmap_mode="r")
bm25_index = json.loads(
    (INDEX / "clinical_bm25_index.json").read_text(encoding="utf-8")
)

bm25 = load_module(
    "bm25_module", ROOT / "scripts" / "build_bm25_index.py"
)
semantic = load_module(
    "semantic_module", ROOT / "scripts" / "build_semantic_index.py"
)

model = SentenceTransformer(
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    local_files_only=True,
)

questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))

for q in questions:
    if q["question_id"] not in ["Q03", "Q05", "Q16"]:
        continue

    query = expand_query(q["question"])
    medicine_id = q.get("medicine_id") or None
    expected = set(q["expected_retrieval_chunk_ids"])

    bm_results = bm25.query(
        bm25_index, chunks, query, TOP_K, medicine_id
    )
    sem_results = semantic.semantic_query(
        model, vectors, chunks, query, TOP_K, medicine_id
    )

    print("\n==========", q["question_id"], "==========")
    print("QUESTION:", q["question"])
    print("EXPECTED IDS:", sorted(expected))

    for method, results in [
        ("BM25", bm_results),
        ("SEMANTIC", sem_results),
    ]:
        print("\n---", method, "---")
        found = False

        for item in results:
            if item["retrieval_chunk_id"] in expected:
                found = True
                print(
                    "GOLD RANK:", item["rank"],
                    "| ID:", item["retrieval_chunk_id"],
                    "| SCORE:", item.get("score")
                )

        if not found:
            print("Gold not found in top", TOP_K)

print("\nDiagnostic finished.")
