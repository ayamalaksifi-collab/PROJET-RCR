"""Add a manually checked, narrowly scoped ANSM AINS class-evidence layer.

Only five interactions read directly from ANSM September 2023 PDF page 24 are
added. This script does not automatically promote page-level candidate matches
into graph facts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "data" / "knowledge_graph"
NODES_FILE = GRAPH / "nodes.jsonl"
EDGES_FILE = GRAPH / "edges.jsonl"
METADATA_FILE = GRAPH / "graph_metadata.json"
ANSM_PASSAGES = ROOT / "data" / "processed" / "ansm_thesaurus_relevant_interactions.jsonl"

SOURCE_DOCUMENT_ID = "ANSM_THESAURUS_INTERACTIONS_SEPTEMBER_2023"
SOURCE_PDF = "Pharmeazor/documents/ansm-file/ansm_thesaurus_interactions_september_2023.pdf"
SOURCE_VERSION = "September 2023"
PASSAGE_ID = "ANSM-2023-P024"
PARENT_AINS_ID = "class:ains"

SUBCLASSES = {
    "class:ains_derives_acide_propionique",
    "class:ains_derives_acideacetique",
    "class:ains_oxicams",
    "class:ains_coxibs",
}

# Every fact below was checked directly against the page-24 AINS entry.
# Conditional acetylsalicylic-acid wording is intentionally excluded because
# it needs a separate dosage-aware rule.
FACTS = [
    {
        "object_id": "interaction:autres_ains_f94a357989be",
        "target_label": "Autres anti-inflammatoires non stéroïdiens",
        "interaction_level": "association_deconseillee",
        "effect_summary": "Majoration du risque ulcéreux et hémorragique digestif.",
        "evidence_excerpt": "Avec les autres anti-inflammatoires non stéroïdiens : majoration du risque ulcérogène et hémorragique digestif.",
    },
    {
        "object_id": "interaction:antagonistes_de_l_angiotensine_ii_aiia_93bb0612956b",
        "target_label": "Antagonistes des récepteurs de l'angiotensine II",
        "interaction_level": "precaution_emploi",
        "effect_summary": "Insuffisance rénale aiguë chez le patient à risque et réduction de l'effet antihypertenseur.",
        "evidence_excerpt": "Hydrater le malade et surveiller la fonction rénale en début de traitement et régulièrement pendant l’association. Insuffisance rénale aiguë chez le patient à risque ; réduction de l’effet antihypertenseur.",
    },
    {
        "object_id": "interaction:anticoagulants_oraux_127776dbb7ee",
        "target_label": "Anticoagulants oraux",
        "interaction_level": "association_deconseillee",
        "effect_summary": "Augmentation du risque hémorragique de l'anticoagulant oral.",
        "evidence_excerpt": "Association DECONSEILLEE. Si l'association ne peut être évitée, surveillance clinique étroite, voire biologique. Augmentation du risque hémorragique de l'anticoagulant oral.",
    },
    {
        "object_id": "interaction:beta_bloquants_sauf_esmolol_057fc526a362",
        "target_label": "Bêta-bloquants (sauf esmolol)",
        "interaction_level": "a_prendre_en_compte",
        "effect_summary": "Réduction de l'effet antihypertenseur.",
        "evidence_excerpt": "A prendre en compte. Réduction de l'effet antihypertenseur.",
    },
    {
        "object_id": "interaction:diuretiques_d8847e8b47bf",
        "target_label": "Diurétiques",
        "interaction_level": "precaution_emploi",
        "effect_summary": "Insuffisance rénale aiguë chez le patient à risque et réduction de l'effet antihypertenseur.",
        "evidence_excerpt": "Hydrater le malade et surveiller la fonction rénale en début de traitement et régulièrement pendant l'association. Insuffisance rénale aiguë chez le patient à risque ; réduction de l’effet antihypertenseur.",
    },
]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def edge_id(subject: str, predicate: str, obj: str) -> str:
    return "edge:" + hashlib.sha256(f"{subject}|{predicate}|{obj}".encode("utf-8")).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write the validated narrow AINS/ANSM layer.")
    args = parser.parse_args()
    passages = {row["passage_id"]: row for row in read_jsonl(ANSM_PASSAGES)}
    passage = passages.get(PASSAGE_ID)
    if not passage:
        raise ValueError(f"Missing processed ANSM passage {PASSAGE_ID}")
    required_words = ["ANTI-INFLAMMATOIRES NON ST", "ANTICOAGULANTS ORAUX", "Association DECONSEILLEE"]
    if not all(word.casefold() in passage["text"].casefold() for word in required_words):
        raise ValueError("ANSM P024 does not contain the expected AINS/oral-anticoagulant evidence")

    nodes = read_jsonl(NODES_FILE)
    edges = read_jsonl(EDGES_FILE)
    by_id = {row["id"]: row for row in nodes}
    missing = [item for item in [*SUBCLASSES, *(fact["object_id"] for fact in FACTS)] if item not in by_id]
    if missing:
        raise ValueError(f"Missing required graph endpoints: {missing}")
    preview = {"parent_class_nodes": 1, "subclass_edges": len(SUBCLASSES), "ansm_document_nodes": 1, "ansm_passage_nodes": 1, "class_interaction_edges": len(FACTS), "source_version": SOURCE_VERSION}
    if not args.apply:
        print("READ-ONLY PREVIEW: graph files were not changed.")
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return

    retained_nodes = [row for row in nodes if row["id"] not in {PARENT_AINS_ID, f"doc:{SOURCE_DOCUMENT_ID.lower()}", f"passage:{PASSAGE_ID}"}]
    retained_edges = [row for row in edges if not (row.get("extraction_method") == "manual_verified_ansm_2023_class_entry")]
    new_nodes = [
        {"id": PARENT_AINS_ID, "type": "TherapeuticClass", "label": "Anti-inflammatoires non stéroïdiens (AINS)", "properties": {"classification_scope": "parent_class_for_multi_hop_reasoning", "source": "ANSM Thesaurus September 2023, page 24"}},
        {"id": f"doc:{SOURCE_DOCUMENT_ID.lower()}", "type": "SourceDocument", "label": "Thésaurus des interactions médicamenteuses ANSM - septembre 2023", "properties": {"source_document_id": SOURCE_DOCUMENT_ID, "document_type": "interaction_thesaurus", "source_path": SOURCE_PDF, "authority": "ANSM (France, institutional source)", "source_version": SOURCE_VERSION}},
        {"id": f"passage:{PASSAGE_ID}", "type": "Passage", "label": "ANSM Thesaurus - AINS interactions (PDF page 24)", "properties": {"passage_id": PASSAGE_ID, "source_document_id": SOURCE_DOCUMENT_ID, "section": "ANTI-INFLAMMATOIRES NON STÉROÏDIENS", "page_start": 24, "page_end": 24, "source_pdf": SOURCE_PDF, "source_version": SOURCE_VERSION, "source_type": "interaction_thesaurus", "verification_status": "manually_verified_for_selected_ains_relations", "text": passage["text"]}},
    ]
    evidence = [{"evidence_passage_id": PASSAGE_ID, "source_document_id": SOURCE_DOCUMENT_ID, "source_version": SOURCE_VERSION, "section": "ANTI-INFLAMMATOIRES NON STÉROÏDIENS", "page_start": 24, "page_end": 24, "source_pdf": SOURCE_PDF}]
    new_edges = [
        {"edge_id": edge_id(f"doc:{SOURCE_DOCUMENT_ID.lower()}", "contains_passage", f"passage:{PASSAGE_ID}"), "subject_id": f"doc:{SOURCE_DOCUMENT_ID.lower()}", "predicate": "contains_passage", "object_id": f"passage:{PASSAGE_ID}", "source_dataset": "data/processed/ansm_thesaurus_relevant_interactions.jsonl", "extraction_method": "manual_verified_ansm_2023_class_entry", "verification_status": "manually_verified", "properties": {"passage_id": PASSAGE_ID, "page_start": 24, "page_end": 24, "source_version": SOURCE_VERSION}},
    ]
    for subclass in sorted(SUBCLASSES):
        new_edges.append({"edge_id": edge_id(subclass, "is_subclass_of", PARENT_AINS_ID), "subject_id": subclass, "predicate": "is_subclass_of", "object_id": PARENT_AINS_ID, "source_dataset": "data/knowledge_graph/therapeutic_class_mapping.json", "extraction_method": "manual_verified_ansm_2023_class_entry", "verification_status": "manually_curated_from_verified_atc", "properties": {"clinical_inference_allowed": False, "purpose": "multi_hop_class_navigation"}})
    for fact in FACTS:
        new_edges.append({"edge_id": edge_id(PARENT_AINS_ID, "has_class_interaction", fact["object_id"]), "subject_id": PARENT_AINS_ID, "predicate": "has_class_interaction", "object_id": fact["object_id"], "source_dataset": "data/processed/ansm_thesaurus_relevant_interactions.jsonl", "extraction_method": "manual_verified_ansm_2023_class_entry", "verification_status": "manually_verified", "properties": {"evidence_scope": "class_level", "interaction_level": fact["interaction_level"], "effect_summary": fact["effect_summary"], "evidence_excerpt": fact["evidence_excerpt"], "target_label": fact["target_label"], "source_version": SOURCE_VERSION, "not_medicine_specific": True}, "evidence": evidence})
    final_nodes = sorted(retained_nodes + new_nodes, key=lambda row: row["id"])
    final_edges = sorted(retained_edges + new_edges, key=lambda row: (row["subject_id"], row["predicate"], row["object_id"]))
    node_ids = {row["id"] for row in final_nodes}
    endpoint_errors = sorted({endpoint for edge in final_edges for endpoint in (edge["subject_id"], edge["object_id"]) if endpoint not in node_ids})
    if endpoint_errors:
        raise ValueError(f"Refusing to write graph with missing endpoints: {endpoint_errors[:10]}")
    write_jsonl(NODES_FILE, final_nodes)
    write_jsonl(EDGES_FILE, final_edges)
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    metadata["ansm_class_evidence_layer"] = {**preview, "scope": "Only manually checked AINS class interactions from ANSM PDF page 24.", "safety_note": "These edges are class_level evidence and must never be presented as medicine-specific RCP facts."}
    metadata["counts"]["total_nodes"] = len(final_nodes)
    metadata["counts"]["total_edges"] = len(final_edges)
    metadata["counts"]["node_types"] = dict(sorted(Counter(row["type"] for row in final_nodes).items()))
    metadata["counts"]["relation_types"] = dict(sorted(Counter(row["predicate"] for row in final_edges).items()))
    METADATA_FILE.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Verified ANSM AINS class-evidence layer applied.")
    print(json.dumps(preview, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
