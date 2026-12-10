"""
Evaluate BM25, Semantic Search, and Hybrid Search (RRF)
on manually judged clinical retrieval questions.

Run from the project root:
python scripts/evaluate_hybrid.py --questions evaluation_questions_q01-q15.json --top-k 3

Outputs:
results/hybrid_retrieval_evaluation.json
results/hybrid_retrieval_evaluation.csv
"""

import argparse
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

PROJECT_DIR = Path(__file__).resolve().parent.parent
INDEX_DIR = PROJECT_DIR / "data" / "indexes"
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RRF_K = 60
SYNONYMS = {
    "entreposer": "conserver conservation",
    "épileptique": "convulsions troubles convulsifs épilepsie",
    "epileptique": "convulsions troubles convulsifs épilepsie",
    "adolescent": "enfant de moins de 15 ans",
    "reins": "rénale insuffisance rénale",
    "rein": "rénale insuffisance rénale",
    "très mal": "sévère",
    "enceinte": "grossesse",
}

def expand_query(q: str) -> str:
    low = q.lower()
    extra = [v for k, v in SYNONYMS.items() if k in low]
    return q + " " + " ".join(extra) if extra else q

def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load Python module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_jsonl(path: Path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def metric_for_question(results, expected_ids):
    ranks = [
        item["rank"]
        for item in results
        if item["retrieval_chunk_id"] in expected_ids
    ]
    first_rank = min(ranks) if ranks else None
    return {
        "hit_at_k": 1 if first_rank is not None else 0,
        "reciprocal_rank": 1.0 / first_rank if first_rank is not None else 0.0,
        "first_relevant_rank": first_rank,
    }



def reciprocal_rank_fusion(
    bm25_results,
    semantic_results,
    top_k,
    rrf_k=RRF_K,
    bm25_weight=1.0,
    semantic_weight=1.0,
):
    """Fuse BM25 and semantic rankings using weighted RRF."""
    fused = {}

    for result_list, weight, method in (
        (bm25_results, bm25_weight, "bm25"),
        (semantic_results, semantic_weight, "semantic"),
    ):
        for item in result_list:
            chunk_id = item["retrieval_chunk_id"]

            if chunk_id not in fused:
                fused[chunk_id] = {
                    "rrf_score": 0.0,
                    "details": item.copy(),
                    "bm25_rank": None,
                    "semantic_rank": None,
                }

            fused[chunk_id]["rrf_score"] += weight / (rrf_k + item["rank"])

            fused[chunk_id][f"{method}_rank"] = item["rank"]

    ordered = sorted(
        fused.values(),
        key=lambda x: (
            -x["rrf_score"],
            x["details"]["retrieval_chunk_id"],
        ),
    )

    output = []

    for rank, entry in enumerate(ordered[:top_k], start=1):
        result = entry["details"].copy()
        result["rank"] = rank
        result["rrf_score"] = round(entry["rrf_score"], 8)
        result["bm25_rank"] = entry["bm25_rank"]
        result["semantic_rank"] = entry["semantic_rank"]
        output.append(result)

    return output



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=PROJECT_DIR / "evaluation_questions.json")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--candidate-k", type=int, default=50)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_DIR / "results")
    parser.add_argument("--bm25-weight", type=float, default=1.0)
    parser.add_argument("--expand", action="store_true")
    args = parser.parse_args()
    if args.top_k < 1 or args.candidate_k < args.top_k:
       parser.error("--top-k must be positive and --candidate-k must be >= --top-k")

    questions_path = args.questions if args.questions.is_absolute() else PROJECT_DIR / args.questions
    chunks_path = INDEX_DIR / "clinical_embedding_metadata.jsonl"
    vectors_path = INDEX_DIR / "clinical_embeddings.npy"
    bm25_path = INDEX_DIR / "clinical_bm25_index.json"

    required = [questions_path, chunks_path, vectors_path, bm25_path]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing required files:\n" + "\n".join(missing))

    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    if not isinstance(questions, list) or not questions:
        raise ValueError("The questions file must contain a non-empty JSON array.")

    chunks = read_jsonl(chunks_path)
    vectors = np.load(vectors_path, mmap_mode="r")
    bm25_index = json.loads(bm25_path.read_text(encoding="utf-8"))

    if len(chunks) != vectors.shape[0]:
        raise ValueError(f"Metadata/vector mismatch: {len(chunks)} vs {vectors.shape[0]}")
    if bm25_index.get("document_ids") != [c["retrieval_chunk_id"] for c in chunks]:
        raise ValueError("BM25 index order does not match semantic metadata order.")
    if bm25_index.get("document_count") != len(chunks):
        raise ValueError("BM25 document_count does not match metadata count.")

    all_ids = {c["retrieval_chunk_id"] for c in chunks}
    for q in questions:
        for key in ("question_id", "question", "expected_retrieval_chunk_ids"):
            if key not in q:
                raise ValueError(f"{q.get('question_id', 'Question')} is missing field: {key}")
        expected = q["expected_retrieval_chunk_ids"]
        if not isinstance(expected, list) or not expected:
            raise ValueError(f"{q['question_id']} has no expected_retrieval_chunk_ids.")
        unknown = set(expected) - all_ids
        if unknown:
            raise ValueError(f"{q['question_id']} has expected IDs absent from index: {sorted(unknown)}")

    bm25_module = load_module("build_bm25_index", PROJECT_DIR / "scripts" / "build_bm25_index.py")
    semantic_module = load_module("build_semantic_index", PROJECT_DIR / "scripts" / "build_semantic_index.py")
    model = SentenceTransformer(MODEL_NAME, local_files_only=True)

    detailed = []
    for q in questions:
        qid = q["question_id"]
        query = expand_query(q["question"]) if args.expand else q["question"]
        if args.expand and query != q["question"]:
            print("   REQUETE ETENDUE:", query)
        medicine_id = q.get("medicine_id") or None
        expected = set(q["expected_retrieval_chunk_ids"])

        # Retrieve a candidate pool, then compare each method at top-k and fuse with RRF.
        bm25_candidates = bm25_module.query(
            bm25_index, chunks, query, args.candidate_k, medicine_id
        )
        semantic_candidates = semantic_module.semantic_query(
            model, vectors, chunks, query, args.candidate_k, medicine_id
        )

        bm25_results = bm25_candidates[:args.top_k]
        semantic_results = semantic_candidates[:args.top_k]
        hybrid_results = reciprocal_rank_fusion(
        bm25_candidates, semantic_candidates, args.top_k,
        bm25_weight=args.bm25_weight,
        )
        bm25_metric = metric_for_question(bm25_results, expected)
        semantic_metric = metric_for_question(semantic_results, expected)
        hybrid_metric = metric_for_question(hybrid_results, expected)

        detailed.append({
            "question_id": qid,
            "question": query,
            "medicine_id": medicine_id,
            "expected_retrieval_chunk_ids": sorted(expected),
            "bm25": {**bm25_metric, "top_results": bm25_results},
            "semantic": {**semantic_metric, "top_results": semantic_results},
            "hybrid": {**hybrid_metric, "top_results": hybrid_results},
        })

        print(
            f"{qid}: BM25 Hit@{args.top_k}={bm25_metric['hit_at_k']} "
            f"MRR={bm25_metric['reciprocal_rank']:.3f} | "
            f"Semantic Hit@{args.top_k}={semantic_metric['hit_at_k']} "
            f"MRR={semantic_metric['reciprocal_rank']:.3f} | "
            f"Hybrid Hit@{args.top_k}={hybrid_metric['hit_at_k']} "
            f"MRR={hybrid_metric['reciprocal_rank']:.3f}"
        )

    n = len(detailed)
    summary = {
        "question_count": n,
        "top_k": args.top_k,
        "candidate_k": args.candidate_k,
        "fusion": "Reciprocal Rank Fusion (RRF)",
        "rrf_k": RRF_K,
    }
    for method in ("bm25", "semantic", "hybrid"):
        summary[method] = {
            f"hit@{args.top_k}": sum(x[method]["hit_at_k"] for x in detailed) / n,
            f"mrr@{args.top_k}": sum(x[method]["reciprocal_rank"] for x in detailed) / n,
        }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "hybrid_retrieval_evaluation.json"
    csv_path = args.output_dir / "hybrid_retrieval_evaluation.csv"
    json_path.write_text(
        json.dumps({"summary": summary, "questions": detailed}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    fields = ["question_id"]
    for method in ("bm25", "semantic", "hybrid"):
        fields += [
            f"{method}_hit_at_k",
            f"{method}_first_rank",
            f"{method}_reciprocal_rank",
        ]

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for item in detailed:
            row = {"question_id": item["question_id"]}
            for method in ("bm25", "semantic", "hybrid"):
                row[f"{method}_hit_at_k"] = item[method]["hit_at_k"]
                row[f"{method}_first_rank"] = item[method]["first_relevant_rank"] or ""
                row[f"{method}_reciprocal_rank"] = item[method]["reciprocal_rank"]
            writer.writerow(row)

    print("\n=== FINAL SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nSaved: {json_path}")
    print(f"Saved: {csv_path}")


if __name__ == "__main__":
    main()
