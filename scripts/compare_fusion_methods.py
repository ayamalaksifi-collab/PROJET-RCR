
import argparse
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "data" / "indexes"
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RRF_K = 60
TOP_K = 3
CANDIDATE_K = 100


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expand_query(question):
    synonyms = {
        "entreposer": "conserver conservation",
        "Ã©pileptique": "convulsions troubles convulsifs Ã©pilepsie",
        "epileptique": "convulsions troubles convulsifs Ã©pilepsie",
        "adolescent": "enfant de moins de 15 ans",
        "reins": "rÃ©nale insuffisance rÃ©nale",
        "rein": "rÃ©nale insuffisance rÃ©nale",
        "trÃ¨s mal": "sÃ©vÃ¨re",
        "enceinte": "grossesse",
    }
    low = question.lower()
    extra = [v for k, v in synonyms.items() if k in low]
    return question + " " + " ".join(extra) if extra else question


def fuse(bm25, semantic, method):
    entries = {}

    for results, source in ((bm25, "bm25"), (semantic, "semantic")):
        for item in results:
            cid = item["retrieval_chunk_id"]
            if cid not in entries:
                entries[cid] = {
                    "details": item.copy(),
                    "bm25_rank": None,
                    "semantic_rank": None,
                }
            entries[cid][source + "_rank"] = item["rank"]

    scored = []

    for cid, entry in entries.items():
        b = entry["bm25_rank"]
        s = entry["semantic_rank"]

        if method == "rrf1":
            score = (1 / (RRF_K + b) if b else 0)
            score += (1 / (RRF_K + s) if s else 0)

        elif method == "rrf2":
            score = (2 / (RRF_K + b) if b else 0)
            score += (1 / (RRF_K + s) if s else 0)

        elif method == "bm25_preservation":
            score = (1 / b if b else 0)
            score += (0.25 / s if s else 0)

        scored.append((score, cid, entry))

    scored.sort(key=lambda x: (-x[0], x[1]))

    output = []
    for rank, (score, cid, entry) in enumerate(scored[:TOP_K], 1):
        result = entry["details"].copy()
        result["rank"] = rank
        result["fusion_score"] = round(score, 8)
        result["bm25_rank"] = entry["bm25_rank"]
        result["semantic_rank"] = entry["semantic_rank"]
        output.append(result)

    return output


def metric(results, expected):
    ranks = [
        x["rank"] for x in results
        if x["retrieval_chunk_id"] in expected
    ]
    first = min(ranks) if ranks else None
    return (1 if first else 0, 1 / first if first else 0, first)


def main():
    questions_path = ROOT / "evaluation_questions_q01-q25_gold2.json"
    questions = json.loads(questions_path.read_text(encoding="utf-8"))

    chunks_path = INDEX / "clinical_embedding_metadata.jsonl"
    vectors_path = INDEX / "clinical_embeddings.npy"
    bm25_path = INDEX / "clinical_bm25_index.json"

    chunks = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    vectors = np.load(vectors_path, mmap_mode="r")
    bm25_index = json.loads(bm25_path.read_text(encoding="utf-8"))

    bm25_module = load_module(
        "bm25_compare", ROOT / "scripts" / "build_bm25_index.py"
    )
    semantic_module = load_module(
        "semantic_compare", ROOT / "scripts" / "build_semantic_index.py"
    )

    evaluator_module = load_module(
    "evaluate_hybrid_original",
    ROOT / "scripts" / "evaluate_hybrid.py"
    )
    model = SentenceTransformer(MODEL_NAME, local_files_only=True)

    methods = ["rrf1", "rrf2", "bm25_preservation"]
    totals = {
        m: {"hits": 0, "mrr": 0.0}
        for m in methods
    }
    rows = []

    for q in questions:
        query = evaluator_module.expand_query(q["question"])
        medicine_id = q.get("medicine_id") or None
        expected = set(q["expected_retrieval_chunk_ids"])

        bm25 = bm25_module.query(
            bm25_index, chunks, query, CANDIDATE_K, medicine_id
        )
        semantic = semantic_module.semantic_query(
            model, vectors, chunks, query, CANDIDATE_K, medicine_id
        )

        row = {"question_id": q["question_id"]}

        for method in methods:
            results = fuse(bm25, semantic, method)
            hit, rr, rank = metric(results, expected)

            totals[method]["hits"] += hit
            totals[method]["mrr"] += rr

            row[method + "_hit"] = hit
            row[method + "_rank"] = rank or ""
            row[method + "_mrr"] = round(rr, 4)

            if q["question_id"] in ("Q03", "Q05"):
                print(
                    q["question_id"], method,
                    "| expected rank:", rank,
                    "| top results:",
                    [
                        (
                            x["rank"],
                            x["retrieval_chunk_id"],
                            x["bm25_rank"],
                            x["semantic_rank"],
                        )
                        for x in results
                    ],
                )

        rows.append(row)

    n = len(questions)
    print("\n========== COMPARISON SUMMARY ==========")

    for method in methods:
        hit = totals[method]["hits"] / n
        mrr = totals[method]["mrr"] / n
        print(
            method,
            "| Hit@3:", round(hit, 4),
            "| MRR@3:", round(mrr, 4),
        )

    output_dir = ROOT / "results" / "fusion_comparison"
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "fusion_comparison.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print("\nCSV saved:", csv_path)


if __name__ == "__main__":
    main()
