
"""
Evaluate BM25 vs Semantic vs Hybrid Search.

Expected input: evaluation_questions.json
It must contain a JSON array. Each item needs:
  question_id, question, expected_retrieval_chunk_ids
Optional: medicine_id

Run from the project root:
  python scripts/evaluate_retrieval.py --questions evaluation_questions.json --top-k 3

Outputs:
  results/retrieval_evaluation.json
  results/retrieval_evaluation.csv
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
        "reciprocal_rank": (
            1.0 / first_rank if first_rank is not None else 0.0
        ),
        "first_relevant_rank": first_rank,
    }


def reciprocal_rank_fusion(
    bm25_results,
    semantic_results,
    top_k,
    rrf_k=60
):
    """
    Combine BM25 and Semantic rankings using Reciprocal Rank Fusion.

    Formula:
    RRF_score(d) = 1/(k + rank_BM25)
                   + 1/(k + rank_Semantic)

    Chunks are matched using retrieval_chunk_id.
    """

    fused = {}

    # Add BM25 results.
    for result in bm25_results:
        chunk_id = result["retrieval_chunk_id"]

        fused[chunk_id] = {
            **result,
            "rrf_score": 1.0 / (rrf_k + result["rank"]),
        }

    # Add Semantic results.
    for result in semantic_results:
        chunk_id = result["retrieval_chunk_id"]

        semantic_score = 1.0 / (rrf_k + result["rank"])

        if chunk_id in fused:
            fused[chunk_id]["rrf_score"] += semantic_score

        else:
            fused[chunk_id] = {
                **result,
                "rrf_score": semantic_score,
            }

    # Sort by RRF score.
    ordered = sorted(
        fused.values(),
        key=lambda item: (
            -item["rrf_score"],
            item["retrieval_chunk_id"],
        ),
    )[:top_k]

    # Assign new hybrid ranks.
    for rank, item in enumerate(ordered, start=1):
        item["rank"] = rank
        item["rrf_score"] = round(item["rrf_score"], 8)

    return ordered


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--questions",
        type=Path,
        default=PROJECT_DIR / "evaluation_questions.json"
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=3
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_DIR / "results"
    )

    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be at least 1")

    questions_path = (
        args.questions
        if args.questions.is_absolute()
        else PROJECT_DIR / args.questions
    )

    chunks_path = INDEX_DIR / "clinical_embedding_metadata.jsonl"
    vectors_path = INDEX_DIR / "clinical_embeddings.npy"
    bm25_path = INDEX_DIR / "clinical_bm25_index.json"

    # Check required files.
    required = [
        questions_path,
        chunks_path,
        vectors_path,
        bm25_path
    ]

    missing = [
        str(path)
        for path in required
        if not path.exists()
    ]

    if missing:
        raise FileNotFoundError(
            "Missing required files:\n" + "\n".join(missing)
        )

    # Load questions and indexes.
    questions = json.loads(
        questions_path.read_text(encoding="utf-8")
    )

    if not isinstance(questions, list) or not questions:
        raise ValueError(
            "The questions file must contain a non-empty JSON array."
        )

    chunks = read_jsonl(chunks_path)

    vectors = np.load(
        vectors_path,
        mmap_mode="r"
    )

    bm25_index = json.loads(
        bm25_path.read_text(encoding="utf-8")
    )

    # Validate index alignment.
    if len(chunks) != vectors.shape[0]:
        raise ValueError(
            f"Metadata/vector mismatch: {len(chunks)} vs {vectors.shape[0]}"
        )

    if bm25_index.get("document_ids") != [
        chunk["retrieval_chunk_id"] for chunk in chunks
    ]:
        raise ValueError(
            "BM25 index order does not match semantic metadata order."
        )

    if bm25_index.get("document_count") != len(chunks):
        raise ValueError(
            "BM25 document_count does not match metadata count."
        )

    # Validate expected chunk IDs.
    expected_ids_all = {
        chunk["retrieval_chunk_id"]
        for chunk in chunks
    }

    for q in questions:

        for key in (
            "question_id",
            "question",
            "expected_retrieval_chunk_ids"
        ):
            if key not in q:
                raise ValueError(
                    f"{q.get('question_id', 'Question')} "
                    f"is missing field: {key}"
                )

        if (
            not isinstance(q["expected_retrieval_chunk_ids"], list)
            or not q["expected_retrieval_chunk_ids"]
        ):
            raise ValueError(
                f"{q['question_id']} has no expected_retrieval_chunk_ids."
            )

        unknown = (
            set(q["expected_retrieval_chunk_ids"])
            - expected_ids_all
        )

        if unknown:
            raise ValueError(
                f"{q['question_id']} contains expected chunk IDs "
                f"absent from index: {sorted(unknown)}"
            )

    # Load retrieval modules.
    bm25_module = load_module(
        "build_bm25_index",
        PROJECT_DIR / "scripts" / "build_bm25_index.py"
    )

    semantic_module = load_module(
        "build_semantic_index",
        PROJECT_DIR / "scripts" / "build_semantic_index.py"
    )

    # Load the same multilingual MiniLM model.
    model = SentenceTransformer(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        local_files_only=True,
    )

    detailed = []

    # Evaluate all questions.
    for q in questions:

        qid = q["question_id"]
        question = q["question"]
        medicine_id = q.get("medicine_id") or None

        expected = set(
            q["expected_retrieval_chunk_ids"]
        )

        # Retrieve Top-20 candidates from both methods.
        candidate_k = 20

        bm25_candidates = bm25_module.query(
            bm25_index,
            chunks,
            question,
            candidate_k,
            medicine_id
        )

        semantic_candidates = semantic_module.semantic_query(
            model,
            vectors,
            chunks,
            question,
            candidate_k,
            medicine_id
        )

        # Original Top-K results.
        bm25_results = bm25_candidates[:args.top_k]

        semantic_results = semantic_candidates[:args.top_k]

        # Hybrid retrieval using RRF.
        hybrid_results = reciprocal_rank_fusion(
            bm25_candidates,
            semantic_candidates,
            args.top_k,
            rrf_k=60
        )

        # Calculate metrics.
        bm25_metric = metric_for_question(
            bm25_results,
            expected
        )

        semantic_metric = metric_for_question(
            semantic_results,
            expected
        )

        hybrid_metric = metric_for_question(
            hybrid_results,
            expected
        )

        # Save detailed results.
        detailed.append({

            "question_id": qid,

            "question": question,

            "medicine_id": medicine_id,

            "expected_retrieval_chunk_ids": sorted(expected),

            "bm25": {
                **bm25_metric,
                "top_results": bm25_results,
            },

            "semantic": {
                **semantic_metric,
                "top_results": semantic_results,
            },

            "hybrid": {
                **hybrid_metric,
                "top_results": hybrid_results,
            },

        })

        # Print per-question results.
        print(
            f"{qid}: "
            f"BM25 Hit@{args.top_k}={bm25_metric['hit_at_k']} "
            f"MRR={bm25_metric['reciprocal_rank']:.3f} | "

            f"Semantic Hit@{args.top_k}={semantic_metric['hit_at_k']} "
            f"MRR={semantic_metric['reciprocal_rank']:.3f} | "

            f"Hybrid Hit@{args.top_k}={hybrid_metric['hit_at_k']} "
            f"MRR={hybrid_metric['reciprocal_rank']:.3f}"
        )

    # Calculate global metrics.
    n = len(detailed)

    summary = {

        "question_count": n,

        "top_k": args.top_k,

        "bm25": {
            f"hit@{args.top_k}": sum(
                x["bm25"]["hit_at_k"]
                for x in detailed
            ) / n,

            f"mrr@{args.top_k}": sum(
                x["bm25"]["reciprocal_rank"]
                for x in detailed
            ) / n,
        },

        "semantic": {
            f"hit@{args.top_k}": sum(
                x["semantic"]["hit_at_k"]
                for x in detailed
            ) / n,

            f"mrr@{args.top_k}": sum(
                x["semantic"]["reciprocal_rank"]
                for x in detailed
            ) / n,
        },

        "hybrid": {
            f"hit@{args.top_k}": sum(
                x["hybrid"]["hit_at_k"]
                for x in detailed
            ) / n,

            f"mrr@{args.top_k}": sum(
                x["hybrid"]["reciprocal_rank"]
                for x in detailed
            ) / n,
        },

        "note": (
            "A question is a hit if at least one expected chunk "
            "appears in the top-k. MRR uses the rank of the first "
            "expected chunk."
        ),
    }

    # Create output directory.
    args.output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    json_path = (
        args.output_dir / "retrieval_evaluation.json"
    )

    csv_path = (
        args.output_dir / "retrieval_evaluation.csv"
    )

    # Save JSON results.
    json_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "questions": detailed
            },
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # Save CSV results.
    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=[
                "question_id",

                "bm25_hit_at_k",
                "bm25_first_rank",
                "bm25_reciprocal_rank",

                "semantic_hit_at_k",
                "semantic_first_rank",
                "semantic_reciprocal_rank",

                "hybrid_hit_at_k",
                "hybrid_first_rank",
                "hybrid_reciprocal_rank",
            ]
        )

        writer.writeheader()

        for item in detailed:

            writer.writerow({

                "question_id": item["question_id"],

                "bm25_hit_at_k": item["bm25"]["hit_at_k"],
                "bm25_first_rank": (
                    item["bm25"]["first_relevant_rank"] or ""
                ),
                "bm25_reciprocal_rank": (
                    item["bm25"]["reciprocal_rank"]
                ),

                "semantic_hit_at_k": item["semantic"]["hit_at_k"],
                "semantic_first_rank": (
                    item["semantic"]["first_relevant_rank"] or ""
                ),
                "semantic_reciprocal_rank": (
                    item["semantic"]["reciprocal_rank"]
                ),

                "hybrid_hit_at_k": item["hybrid"]["hit_at_k"],
                "hybrid_first_rank": (
                    item["hybrid"]["first_relevant_rank"] or ""
                ),
                "hybrid_reciprocal_rank": (
                    item["hybrid"]["reciprocal_rank"]
                ),

            })

    # Print global summary.
    print("\n========== GLOBAL RESULTS ==========")

    print(f"Number of questions: {n}")

    print(f"Top-K: {args.top_k}")

    for method in ("bm25", "semantic", "hybrid"):

        print(f"\n{method.upper()}")

        print(
            f"Hit@{args.top_k}: "
            f"{summary[method][f'hit@{args.top_k}']:.3f}"
        )

        print(
            f"MRR@{args.top_k}: "
            f"{summary[method][f'mrr@{args.top_k}']:.3f}"
        )

    print("\nFiles saved:")

    print(json_path)

    print(csv_path)


if __name__ == "__main__":
    main()
