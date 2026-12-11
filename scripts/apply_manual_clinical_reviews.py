"""Apply narrowly scoped, source-checked clinical edge review records.

The review log contains only relations directly checked against their cited
local source. This does not promote any other extracted graph candidates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH_DIR = ROOT / "data" / "knowledge_graph"
EDGES_FILE = GRAPH_DIR / "edges.jsonl"
METADATA_FILE = GRAPH_DIR / "graph_metadata.json"
REVIEWS_FILE = GRAPH_DIR / "manual_clinical_reviews.jsonl"
PASSAGES_FILE = ROOT / "data" / "processed" / "clinical_passages.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def verify_record(record: dict, edges: list[dict], passages: dict[str, dict]) -> dict:
    source_path = ROOT / record["source_pdf"]
    if not source_path.is_file():
        raise ValueError(f"Review {record['review_id']}: source PDF is missing: {record['source_pdf']}")
    digest = hashlib.sha256(source_path.read_bytes()).hexdigest().upper()
    if digest != record["source_sha256"].upper():
        raise ValueError(f"Review {record['review_id']}: PDF checksum changed; re-review the source before applying.")

    matching = [edge for edge in edges if edge.get("edge_id") == record["edge_id"]]
    if len(matching) != 1:
        raise ValueError(f"Review {record['review_id']}: expected exactly one matching edge, found {len(matching)}.")
    edge = matching[0]
    for field in ("subject_id", "predicate", "object_id"):
        if edge.get(field) != record[field]:
            raise ValueError(f"Review {record['review_id']}: edge {field} no longer matches the review record.")
    evidence = [item for item in edge.get("evidence", [])
                if item.get("evidence_passage_id") == record["evidence_passage_id"]]
    if len(evidence) != 1:
        raise ValueError(f"Review {record['review_id']}: expected one exact source passage on the edge.")
    source = evidence[0]
    if (source.get("source_document_id") != record["source_document_id"]
            or source.get("source_pdf") != record["source_pdf"]
            or source.get("section") != record["section"]
            or source.get("page_start") != record["page_start"]
            or source.get("page_end") != record["page_end"]):
        raise ValueError(f"Review {record['review_id']}: source location no longer matches the review record.")
    passage = passages.get(record["evidence_passage_id"])
    if not passage or normalize(record["expected_source_phrase"]) not in normalize(passage.get("text", "")):
        raise ValueError(f"Review {record['review_id']}: expected phrase not found in the linked passage text.")
    edge["verification_status"] = "manually_verified"
    edge["manual_review"] = {
        "review_id": record["review_id"],
        "reviewed_at_utc": record["reviewed_at_utc"],
        "review_method": record["review_method"],
        "source_pdf_sha256": digest,
        "source_section": record["section"],
        "source_page": record["page_start"],
        "review_note": record["review_note"],
    }
    return edge


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Validate review records without writing graph files.")
    args = parser.parse_args()
    edges = read_jsonl(EDGES_FILE)
    records = read_jsonl(REVIEWS_FILE)
    passages = {row["passage_id"]: row for row in read_jsonl(PASSAGES_FILE)}
    applied = [verify_record(record, edges, passages) for record in records]
    if args.dry_run:
        print(f"Validated {len(applied)} narrow manual review record(s); no graph files changed.")
        return
    EDGES_FILE.write_text("".join(json.dumps(edge, ensure_ascii=False) + "\n" for edge in edges), encoding="utf-8")
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    metadata["manual_clinical_reviews"] = {
        "applied_at_utc": datetime.now(timezone.utc).isoformat(),
        "review_log": str(REVIEWS_FILE.relative_to(ROOT)).replace("\\", "/"),
        "reviewed_edge_count": len(applied),
        "review_ids": [record["review_id"] for record in records],
        "policy": "Only the exact edge and source locations in the manual review log are marked manually_verified.",
    }
    METADATA_FILE.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Applied {len(applied)} manually reviewed clinical edge(s).")


if __name__ == "__main__":
    main()
