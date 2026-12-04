#!/usr/bin/env python3
"""Audit knowledge-graph relations and build a reproducible 30-edge sample."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[1]
GRAPH_DIR = PROJECT_DIR / "data" / "knowledge_graph"
NODES_FILE = GRAPH_DIR / "nodes.jsonl"
EDGES_FILE = GRAPH_DIR / "edges.jsonl"
METADATA_FILE = GRAPH_DIR / "graph_metadata.json"
PASSAGES_FILE = PROJECT_DIR / "data" / "processed" / "clinical_passages.jsonl"
RESULTS_DIR = PROJECT_DIR / "results"
SAMPLE_SIZE = 30
SEED = 20261204


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    nodes = read_jsonl(NODES_FILE)
    edges = read_jsonl(EDGES_FILE)
    passages = read_jsonl(PASSAGES_FILE)
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    node_by_id = {item["id"]: item for item in nodes}
    passage_by_id = {item["passage_id"]: item for item in passages}

    missing_endpoints: list[str] = []
    for edge in edges:
        for endpoint in (edge["subject_id"], edge["object_id"]):
            if endpoint not in node_by_id:
                missing_endpoints.append(f"{edge['edge_id']}:{endpoint}")

    relation_counts = Counter(edge["predicate"] for edge in edges)
    clinical_edges = [edge for edge in edges if edge["predicate"] in {
        "has_indication",
        "has_contraindication",
        "has_adverse_effect",
        "interacts_with",
    }]
    contraindication_edges = [
        edge for edge in edges if edge["predicate"] == "has_contraindication"
    ]

    review_path = GRAPH_DIR / "review_queue.jsonl"
    review_rows = read_jsonl(review_path) if review_path.exists() else []
    review_reasons = Counter(item["reason"] for item in review_rows)

    random.seed(SEED)
    eligible = [edge for edge in clinical_edges if edge.get("evidence")]
    if len(eligible) < SAMPLE_SIZE:
        eligible = contraindication_edges
    sample = random.sample(eligible, min(SAMPLE_SIZE, len(eligible)))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "knowledge_graph_manual_audit.csv"
    md_path = RESULTS_DIR / "knowledge_graph_audit.md"

    existing_audit: dict[str, dict[str, str]] = {}
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8-sig", newline="\n") as handle:
            existing_audit = {
                row["edge_id"]: row
                for row in csv.DictReader(handle)
                if row.get("edge_id")
            }

    with csv_path.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "sample_id", "edge_id", "relation_type", "subject_id",
            "object_id", "relation_text", "evidence_passage_id",
            "source_document_id", "source_pdf", "page_start", "page_end",
            "citation_excerpt", "manual_supported", "manual_comment",
        ])
        for index, edge in enumerate(sample, start=1):
            evidence = edge["evidence"][0]
            passage = passage_by_id.get(evidence["evidence_passage_id"], {})
            object_node = node_by_id.get(edge["object_id"], {})
            previous = existing_audit.get(edge["edge_id"], {})
            excerpt = str(passage.get("text", "")).replace("\r", " ").replace("\n", " ")
            writer.writerow([
                index,
                edge["edge_id"],
                edge["predicate"],
                edge["subject_id"],
                edge["object_id"],
                object_node.get("label", ""),
                evidence.get("evidence_passage_id", ""),
                evidence.get("source_document_id", ""),
                evidence.get("source_pdf", ""),
                evidence.get("page_start", ""),
                evidence.get("page_end", ""),
                excerpt,
                previous.get("manual_supported", ""),
                previous.get("manual_comment", ""),
            ])

    completed_rows = [
        existing_audit[edge["edge_id"]]
        for edge in sample
        if edge["edge_id"] in existing_audit
        and existing_audit[edge["edge_id"]].get("manual_supported", "").strip()
    ]
    supported_count = sum(
        row["manual_supported"].strip().casefold() in {"oui", "yes", "true", "1"}
        for row in completed_rows
    )
    unsupported_count = sum(
        row["manual_supported"].strip().casefold() in {"non", "no", "false", "0"}
        for row in completed_rows
    )
    pending_count = len(sample) - len(completed_rows)

    lines = [
        "# Audit du graphe de connaissances",
        "",
        "## Résumé",
        "",
        "| Indicateur | Valeur |",
        "|---|---:|",
        f"| Médecines | {metadata['counts']['medicine_nodes_expected']} |",
        f"| Documents sources | {metadata['counts']['source_document_nodes']} |",
        f"| Passages | {metadata['counts']['passage_nodes']} |",
        f"| Noeuds totaux | {metadata['counts']['total_nodes']} |",
        f"| Relations totales | {metadata['counts']['total_edges']} |",
        f"| Relations cliniques candidates | {len(clinical_edges)} |",
        f"| Contre-indications : noeuds | {metadata.get('clinical_extraction', {}).get('contraindications', {}).get('contraindication_nodes_created', 0)} |",
        f"| Contre-indications : relations | {len(contraindication_edges)} |",
        f"| Cas ambigus exclus des relations | {len(review_rows)} |",
        f"| Extrémités d'arêtes manquantes | {len(missing_endpoints)} |",
        f"| Échantillon manuel | {len(sample)} relations |",
        f"| Relations vérifiées manuellement | {len(completed_rows)}/{len(sample)} |",
        f"| Relations soutenues par la citation | {supported_count}/{len(sample)} |",
        f"| Relations non soutenues par la citation | {unsupported_count}/{len(sample)} |",
        f"| Relations restant à vérifier | {pending_count}/{len(sample)} |",
        f"| Taux de justesse | En attente de vérification complète |",
        f"| Graine reproductible | `{SEED}` |",
        "",
        "## Relations par type",
        "",
        "| Type de relation | Nombre |",
        "|---|---:|",
    ]
    for predicate, count in sorted(relation_counts.items()):
        lines.append(f"| `{predicate}` | {count} |")

    lines += [
        "",
        "## Contre-indications ambiguës",
        "",
        "| Raison | Nombre |",
        "|---|---:|",
    ]
    for reason, count in sorted(review_reasons.items()):
        lines.append(f"| `{reason}` | {count} |")

    lines += [
        "",
        "## Échantillon de 30 relations à vérifier manuellement",
        "",
        "Échantillonnage déterministe avec la graine 20261204.",
        "Ce script ne réalise pas de vérification humaine. Les champs de validation du CSV restent vides tant qu'un relecteur ne les renseigne pas.",
        f"Résultat détaillé : `{csv_path.relative_to(PROJECT_DIR).as_posix()}`.",
        "",
        "| # | Relation | Médecine | Citation soutient-elle la relation ? | Relation proposée |",
        "|---:|---|---|---|---|",
    ]
    for index, edge in enumerate(sample, start=1):
        evidence = edge["evidence"][0]
        passage = passage_by_id.get(evidence["evidence_passage_id"], {})
        excerpt = str(passage.get("text", "")).replace("|", "\\|").replace("\n", " ")
        if len(excerpt) > 180:
            excerpt = excerpt[:177] + "..."
        relation_text = str(node_by_id.get(edge["object_id"], {}).get("label", "")).replace("|", "\\|")
        manual_status = existing_audit.get(edge["edge_id"], {}).get("manual_supported", "")
        status = "Oui" if manual_status.casefold() in {"oui", "yes", "true", "1"} else (
            "Non" if manual_status.casefold() in {"non", "no", "false", "0"} else "À vérifier"
        )
        lines.append(
            f"| {index} | `{edge['predicate']}` | `{edge['subject_id']}` | "
            f"{status} | {relation_text} |"
        )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    audit_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    print(json.dumps({
        "relation_counts": dict(sorted(relation_counts.items())),
        "clinical_edges": len(clinical_edges),
        "contraindication_edges": len(contraindication_edges),
        "ambiguous_review_items": len(review_rows),
        "ambiguous_review_reasons": dict(sorted(review_reasons.items())),
        "missing_endpoints": len(missing_endpoints),
        "sample_size": len(sample),
        "sample_seed": SEED,
        "csv": str(csv_path),
        "markdown": str(md_path),
        "csv_sha256": audit_hash,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
