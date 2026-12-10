"""Add/update the ATC-derived TherapeuticClass layer without touching clinical edges."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "data" / "knowledge_graph"
MEDICINES = ROOT / "data" / "processed" / "medicines_cleaned.json"
MAPPING = GRAPH / "therapeutic_class_mapping.json"
NODES = GRAPH / "nodes.jsonl"
EDGES = GRAPH / "edges.jsonl"
METADATA = GRAPH / "graph_metadata.json"


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def edge_id(subject: str, predicate: str, obj: str) -> str:
    return "edge:" + hashlib.sha256(f"{subject}|{predicate}|{obj}".encode("utf-8")).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write the additive class layer; otherwise show a read-only preview.")
    args = parser.parse_args()

    medicine_rows = read_json(MEDICINES)["records"]
    by_medicine = {row["medicine_id"]: row for row in medicine_rows}
    mapping = read_json(MAPPING)
    classes = {item["id"]: item for item in mapping["classes"]}
    rows = mapping["mappings"]

    problems: list[str] = []
    if len(rows) != 40:
        problems.append(f"Expected 40 mappings, found {len(rows)}")
    if len({row["medicine_id"] for row in rows}) != 40:
        problems.append("Medicine IDs are missing or duplicated in the mapping")
    for row in rows:
        medicine = by_medicine.get(row["medicine_id"])
        if not medicine:
            problems.append(f"Unknown medicine {row['medicine_id']}")
        elif medicine.get("atc_code_validated") != row["atc_code"]:
            problems.append(f"ATC mismatch for {row['medicine_id']}: {row['atc_code']} vs {medicine.get('atc_code_validated')}")
        if row["class_id"] not in classes:
            problems.append(f"Unknown class {row['class_id']}")
    if problems:
        raise ValueError("Invalid therapeutic class mapping: " + "; ".join(problems))

    preview = {
        "classes": len(classes),
        "belongs_to_class_edges": len(rows),
        "all_40_medicines_mapped": True,
        "source": mapping["source"],
        "clinical_claims_added": 0,
    }
    if not args.apply:
        print("READ-ONLY PREVIEW: graph files were not changed.")
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return

    existing_nodes = [row for row in read_jsonl(NODES) if row.get("type") != "TherapeuticClass"]
    existing_edges = [row for row in read_jsonl(EDGES) if row.get("predicate") != "belongs_to_class"]
    class_nodes = [
        {
            "id": item["id"], "type": "TherapeuticClass", "label": item["label"],
            "properties": {"atc_source": mapping["source"], "classification_scope": "atc_derived"},
        }
        for item in sorted(classes.values(), key=lambda item: item["id"])
    ]
    class_edges = []
    for row in sorted(rows, key=lambda item: item["medicine_id"]):
        medicine = by_medicine[row["medicine_id"]]
        subject = "dci:" + "".join(
            character for character in medicine["standardized_dci"].lower()
            if character.isalnum() or character in " _"
        ).replace(" ", "_")
        # Reuse the exact existing DCI node ID instead of creating an alternate accent form.
        dci_nodes = [node for node in existing_nodes if node.get("type") == "DCI" and node.get("label") == medicine["standardized_dci"]]
        if len(dci_nodes) != 1:
            raise ValueError(f"Could not locate exactly one DCI node for {medicine['medicine_id']}")
        subject = dci_nodes[0]["id"]
        class_edges.append({
            "edge_id": edge_id(subject, "belongs_to_class", row["class_id"]),
            "subject_id": subject,
            "predicate": "belongs_to_class",
            "object_id": row["class_id"],
            "source_dataset": "data/knowledge_graph/therapeutic_class_mapping.json",
            "extraction_method": "manual_curation_from_verified_atc",
            "verification_status": "manually_curated_from_verified_atc",
            "properties": {
                "medicine_id": row["medicine_id"],
                "atc_code": row["atc_code"],
                "atc_source": mapping["source"],
                "clinical_inference_allowed": False,
            },
        })

    final_nodes = sorted(existing_nodes + class_nodes, key=lambda item: item["id"])
    final_edges = sorted(existing_edges + class_edges, key=lambda item: (item["subject_id"], item["predicate"], item["object_id"]))
    endpoint_ids = {row["id"] for row in final_nodes}
    missing = sorted({identifier for edge in final_edges for identifier in (edge["subject_id"], edge["object_id"]) if identifier not in endpoint_ids})
    if missing:
        raise ValueError(f"Refusing to write: missing endpoints {missing[:10]}")

    write_jsonl(NODES, final_nodes)
    write_jsonl(EDGES, final_edges)
    metadata = read_json(METADATA)
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    metadata.setdefault("inputs", []).append("data/knowledge_graph/therapeutic_class_mapping.json")
    metadata["therapeutic_class_layer"] = {
        **preview,
        "verification_status": "manually_curated_from_verified_atc",
        "note": "This layer adds classification only. It does not assert that a medicine inherits a class-level clinical fact.",
    }
    metadata["counts"]["total_nodes"] = len(final_nodes)
    metadata["counts"]["total_edges"] = len(final_edges)
    metadata["counts"]["node_types"] = dict(sorted(Counter(row["type"] for row in final_nodes).items()))
    metadata["counts"]["relation_types"] = dict(sorted(Counter(row["predicate"] for row in final_edges).items()))
    METADATA.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Therapeutic class layer applied.")
    print(json.dumps(preview, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
