#!/usr/bin/env python3
"""Extract conservative RCP 4.1 indications and 4.5 interaction candidates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[1]
GRAPH_DIR = PROJECT_DIR / "data" / "knowledge_graph"
PASSAGES_FILE = PROJECT_DIR / "data" / "processed" / "clinical_passages.jsonl"
NODES_FILE = GRAPH_DIR / "nodes.jsonl"
EDGES_FILE = GRAPH_DIR / "edges.jsonl"
METADATA_FILE = GRAPH_DIR / "graph_metadata.json"
REVIEW_FILE = GRAPH_DIR / "review_queue.jsonl"

INDICATION_METHOD = "section_4_1_conservative_candidate_rules"
INTERACTION_METHOD = "section_4_5_heading_candidate_rules"
REVIEW_METHOD = "section_4_1_4_5_conservative_candidate_rules"

SECTION_RE = {
    "4.1": re.compile(r"^4\.1(?:\.|\s|$)"),
    "4.5": re.compile(r"^4\.5(?:\.|\s|$)"),
}
INDICATION_BULLET = re.compile(r"^\s*(?:[•●▪◦‣⁃\-–−])\s*(.+?)\s*$")
INTERACTION_BULLET = re.compile(r"^\s*(?:\+|[•●▪◦‣⁃])\s*(.+?)\s*$")
INDICATED_RE = re.compile(r"\best indiqué(?:e|s|es)?\b", re.IGNORECASE)
INDICATION_HEADING = re.compile(
    r"^\s*4\.1\s*\.?\s*indications?\s+th[ée]rapeutiques?\s*",
    re.IGNORECASE,
)
USE_STARTS = (
    "traitement ",
    "prévention ",
    "prevention ",
    "prophylaxie ",
    "prise en charge ",
    "soulagement ",
)
INTERACTION_CUES = re.compile(
    r"\b(?:interaction|association|associé|associe|concomitant|"
    r"concomitante|administration simultanée|majoration|augmentation|"
    r"diminution|risque|effet|concentration|clairance|ne doit pas être "
    r"administré|n'est pas recommandé)\b",
    re.IGNORECASE,
)
GENERIC_INTERACTION_HEADINGS = {
    "associations contre-indiquées",
    "associations contre indiquees",
    "associations déconseillées",
    "associations deconseillees",
    "associations faisant l'objet de précautions d’emploi",
    "associations faisant l objet de precautions d emploi",
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}") from error
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value.casefold()).strip()


def stable_node_id(prefix: str, phrase: str) -> str:
    normalized = unicodedata.normalize("NFKD", phrase)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.casefold()).strip("_")[:70]
    digest = hashlib.sha256(normalize_text(phrase).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{slug or 'unknown'}_{digest}"


def clean_phrase(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" \t\r\n;,.")


def evidence(passage: dict[str, Any]) -> dict[str, Any]:
    return {
        "evidence_passage_id": passage["passage_id"],
        "source_document_id": passage["source_document_id"],
        "section": passage.get("section"),
        "page_start": passage.get("page_start"),
        "page_end": passage.get("page_end"),
        "source_pdf": passage.get("source_pdf"),
    }


def extract_indications(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    extracted: list[str] = []
    review_items: list[tuple[str, str]] = []

    def add_candidate(value: str, *, is_bullet: bool) -> None:
        phrase = clean_phrase(value)
        indicated = INDICATED_RE.search(phrase)
        if indicated:
            tail = phrase[indicated.end():]
            use = re.search(r"\b(?:pour|dans)\b", tail, re.IGNORECASE)
            if not use:
                review_items.append(
                    (phrase, "indication_population_statement_without_specific_use")
                )
                return
            phrase = clean_phrase(tail[use.end():])
            if not phrase:
                review_items.append(
                    (value, "indication_use_phrase_missing_after_pour_or_dans")
                )
                return
            phrase = re.split(r"(?<=[.!?])\s+", phrase, maxsplit=1)[0]

        normalized = normalize_text(phrase)
        if not is_bullet and not normalized.startswith(USE_STARTS) and not indicated:
            return
        if re.search(
            r"(?:[:;,]|\b(?:et|ou|de|des|du|qui|ne|avec|pour|dans|états|etats))\s*$",
            normalized,
        ):
            review_items.append((phrase, "indication_candidate_ends_mid_phrase"))
            return
        extracted.append(phrase)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = INDICATION_HEADING.sub("", line).strip()
        if not line:
            continue

        match = INDICATION_BULLET.match(line)
        if match:
            add_candidate(match.group(1), is_bullet=True)
            continue
        if INDICATED_RE.search(line) or normalize_text(line).startswith(USE_STARTS):
            add_candidate(line, is_bullet=False)

    unique: list[str] = []
    seen: set[str] = set()
    for candidate in extracted:
        key = normalize_text(candidate)
        if len(candidate) >= 4 and key not in seen:
            unique.append(candidate)
            seen.add(key)
    return unique, review_items


def extract_interaction_terms(text: str) -> tuple[list[str], str | None]:
    if "\ufffd" in text:
        return [], "contains_unicode_replacement_characters"

    lines = text.splitlines()
    candidates: list[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line or re.match(r"^4\.5(?:\.|\s|$)", line, re.IGNORECASE):
            continue
        match = INTERACTION_BULLET.match(line)
        if not match:
            continue
        term = clean_phrase(match.group(1))
        if term and normalize_text(term) not in GENERIC_INTERACTION_HEADINGS:
            candidates.append(term)

    blocks = [
        [line.strip() for line in block.splitlines() if line.strip()]
        for block in re.split(r"\n\s*\n", text)
    ]
    blocks = [block for block in blocks if block]
    for index, block in enumerate(blocks[:-1]):
        if len(block) != 1:
            continue
        heading = clean_phrase(block[0])
        normalized_heading = normalize_text(heading)
        if (
            len(heading) > 120
            or len(heading.split()) > 14
            or normalized_heading in GENERIC_INTERACTION_HEADINGS
            or re.match(r"^4\.5(?:\.|\s|$)", heading, re.IGNORECASE)
            or heading[-1:] in ".;:!?"
        ):
            continue
        following_text = " ".join(blocks[index + 1])
        if INTERACTION_CUES.search(following_text):
            candidates.append(heading)

    unique: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = normalize_text(candidate)
        if len(candidate) >= 3 and key not in seen:
            unique.append(candidate)
            seen.add(key)

    if unique:
        return unique, None
    if INTERACTION_CUES.search(text) and len(clean_phrase(text)) > 80:
        return [], "interaction_text_without_clear_partner_heading"
    return [], None


def build_candidate_layer(
    passages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}
    review_rows: list[dict[str, Any]] = []
    section_counts: dict[str, dict[str, Any]] = {}

    for section_prefix, node_type, predicate, method, prefix in (
        ("4.1", "Indication", "has_indication", INDICATION_METHOD, "indication"),
        ("4.5", "InteractionTerm", "interacts_with", INTERACTION_METHOD, "interaction"),
    ):
        selected = [
            passage for passage in passages
            if SECTION_RE[section_prefix].match(str(passage.get("section", "")).strip())
            and str(passage.get("source_type", "")).casefold() == "rcp"
        ]
        occurrence_count = 0
        medicine_ids = {row["medicine_id"] for row in selected if row.get("medicine_id")}
        document_ids = {row["source_document_id"] for row in selected if row.get("source_document_id")}

        for passage in selected:
            if not passage.get("medicine_id") or not passage.get("passage_id"):
                review_rows.append({
                    "review_id": "review:" + hashlib.sha256(
                        f"{section_prefix}|{passage.get('passage_id')}|missing_metadata".encode("utf-8")
                    ).hexdigest()[:16],
                    "relation_type": predicate,
                    "reason": "missing_medicine_or_passage_id",
                    "candidate_text": passage.get("text", ""),
                    "medicine_id": passage.get("medicine_id"),
                    "verification_status": "needs_manual_review",
                    "extraction_method": REVIEW_METHOD,
                    **{key: value for key, value in evidence(passage).items() if key != "evidence_passage_id"},
                    "evidence_passage_id": passage.get("passage_id"),
                })
                continue

            review_candidates: list[tuple[str, str]] = []
            if section_prefix == "4.1":
                candidates, review_candidates = extract_indications(
                    str(passage.get("text", ""))
                )
                if not candidates and not review_candidates and len(
                    clean_phrase(str(passage.get("text", "")))
                ) > 80:
                    review_candidates.append(
                        (str(passage.get("text", "")), "no_clear_indication_phrase")
                    )
            else:
                candidates, reason = extract_interaction_terms(str(passage.get("text", "")))
                if reason:
                    review_candidates.append((str(passage.get("text", "")), reason))

            for candidate_text, reason in review_candidates:
                review_rows.append({
                    "review_id": "review:" + hashlib.sha256(
                        f"{passage['passage_id']}|{reason}|{candidate_text}".encode("utf-8")
                    ).hexdigest()[:16],
                    "relation_type": predicate,
                    "reason": reason,
                    "candidate_text": candidate_text,
                    "medicine_id": passage["medicine_id"],
                    "verification_status": "needs_manual_review",
                    "extraction_method": REVIEW_METHOD,
                    **evidence(passage),
                })

            for candidate in candidates:
                occurrence_count += 1
                object_id = stable_node_id(prefix, candidate)
                nodes.setdefault(object_id, {
                    "id": object_id,
                    "type": node_type,
                    "label": candidate,
                    "properties": {
                        "normalization_status": "source_wording_not_manually_normalized",
                        "relation_scope": f"candidate_extracted_from_rcp_section_{section_prefix}",
                    },
                })
                edge_key = (f"med:{passage['medicine_id']}", predicate, object_id)
                edge = edges.setdefault(edge_key, {
                    "edge_id": "edge:" + hashlib.sha256(
                        "|".join(edge_key).encode("utf-8")
                    ).hexdigest()[:16],
                    "subject_id": edge_key[0],
                    "predicate": predicate,
                    "object_id": object_id,
                    "source_dataset": "data/processed/clinical_passages.jsonl",
                    "extraction_method": method,
                    "verification_status": "extracted_not_manually_verified",
                    "properties": {"evidence_scope": "medicine_specific"},
                    "evidence": [],
                })
                item_evidence = evidence(passage)
                if item_evidence not in edge["evidence"]:
                    edge["evidence"].append(item_evidence)

        section_counts[section_prefix] = {
            "passages_seen": len(selected),
            "documents_seen": len(document_ids),
            "medicines_seen": len(medicine_ids),
            "candidate_occurrences": occurrence_count,
            "unique_candidate_nodes": len({
                row["object_id"] for row in edges.values()
                if row["predicate"] == predicate
            }),
            "candidate_relations": sum(
                row["predicate"] == predicate for row in edges.values()
            ),
            "review_items_created": sum(
                row["relation_type"] == predicate for row in review_rows
            ),
            "method": method,
            "verification_status": "extracted_not_manually_verified",
        }

    return (
        [nodes[key] for key in sorted(nodes)],
        [edges[key] for key in sorted(edges)],
        review_rows,
        section_counts,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write extracted candidates to graph files. Without this flag, only show a preview.",
    )
    args = parser.parse_args()

    for path in (PASSAGES_FILE, NODES_FILE, EDGES_FILE, METADATA_FILE):
        if not path.exists():
            raise FileNotFoundError(f"Required graph input is missing: {path}")

    passages = read_jsonl(PASSAGES_FILE)
    nodes, edges, new_review_rows, section_counts = build_candidate_layer(passages)
    summary = {
        "sections": section_counts,
        "candidate_nodes": len(nodes),
        "candidate_edges": len(edges),
        "review_items": len(new_review_rows),
        "apply": args.apply,
        "examples_by_relation": {},
        "review_examples": [
            {
                "relation_type": row["relation_type"],
                "reason": row["reason"],
                "medicine_id": row["medicine_id"],
                "candidate_text": clean_phrase(row["candidate_text"])[:220],
                "passage_id": row.get("evidence_passage_id"),
                "page_start": row.get("page_start"),
                "page_end": row.get("page_end"),
            }
            for row in new_review_rows[:8]
        ],
    }
    node_labels = {row["id"]: row["label"] for row in nodes}
    for predicate in ("has_indication", "interacts_with"):
        summary["examples_by_relation"][predicate] = [
            {
                "medicine_id": row["subject_id"].removeprefix("med:"),
                "label": node_labels[row["object_id"]],
                "passage_id": row["evidence"][0]["evidence_passage_id"],
                "source_document_id": row["evidence"][0]["source_document_id"],
                "page_start": row["evidence"][0]["page_start"],
                "page_end": row["evidence"][0]["page_end"],
            }
            for row in edges if row["predicate"] == predicate
        ][:12]

    if not args.apply:
        print("READ-ONLY PREVIEW: graph files were not changed.")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print("Review the counts and examples, then rerun with --apply to write the graph.")
        return

    existing_nodes = read_jsonl(NODES_FILE)
    existing_edges = read_jsonl(EDGES_FILE)
    existing_review = read_jsonl(REVIEW_FILE) if REVIEW_FILE.exists() else []

    retained_nodes = [
        row for row in existing_nodes
        if not (
            row.get("type") in {"Indication", "InteractionTerm"}
            and row.get("properties", {}).get("relation_scope")
            in {
                "candidate_extracted_from_rcp_section_4.1",
                "candidate_extracted_from_rcp_section_4.5",
            }
        )
    ]
    retained_edges = [
        row for row in existing_edges
        if row.get("extraction_method") not in {INDICATION_METHOD, INTERACTION_METHOD}
    ]
    retained_review = [
        row for row in existing_review
        if row.get("extraction_method") != REVIEW_METHOD
    ]

    final_nodes = retained_nodes + nodes
    final_edges = retained_edges + edges
    final_review = retained_review + new_review_rows
    node_ids = {row["id"] for row in final_nodes}
    missing_endpoints = sorted({
        endpoint
        for edge in final_edges
        for endpoint in (edge["subject_id"], edge["object_id"])
        if endpoint not in node_ids
    })
    if missing_endpoints:
        raise ValueError(f"Graph contains missing edge endpoints: {missing_endpoints[:10]}")

    write_jsonl(NODES_FILE, final_nodes)
    write_jsonl(EDGES_FILE, final_edges)
    write_jsonl(REVIEW_FILE, final_review)

    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    node_counts = Counter(row["type"] for row in final_nodes)
    relation_counts = Counter(row["predicate"] for row in final_edges)
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    clinical = metadata.setdefault("clinical_extraction", {})
    clinical["indications"] = section_counts["4.1"]
    clinical["interactions"] = section_counts["4.5"]
    metadata["scope"] = (
        "Baseline identity, nomenclature-product, document and passage graph "
        "with source-traceable, unverified RCP section 4.1 indication and "
        "section 4.5 interaction candidates."
    )
    metadata.setdefault("validation", {})["clinical_edges_generated"] = sum(
        relation_counts[predicate]
        for predicate in ("has_indication", "has_contraindication", "interacts_with", "has_adverse_effect")
    )
    metadata["validation"]["clinical_edge_policy"] = (
        "Clinical candidate relations retain source passage evidence and remain "
        "extracted_not_manually_verified until a human reviewer checks them."
    )
    metadata["counts"].update({
        "total_nodes": len(final_nodes),
        "total_edges": len(final_edges),
        "node_types": dict(sorted(node_counts.items())),
        "relation_types": dict(sorted(relation_counts.items())),
    })
    METADATA_FILE.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    summary.update({
        "written_nodes": len(nodes),
        "written_edges": len(edges),
        "review_items_added": len(new_review_rows),
        "missing_edge_endpoints": 0,
    })
    print("Indication and interaction candidate extraction applied.")
    print("Clinical relations remain unverified; review_queue.jsonl holds ambiguous passages.")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
