

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[1]
RULES_FILE = PROJECT_DIR / "data" / "reasoning" / "rules.json"
MEDICINES_FILE = PROJECT_DIR / "data" / "processed" / "medicines_cleaned.json"
NODES_FILE = PROJECT_DIR / "data" / "knowledge_graph" / "nodes.jsonl"
EDGES_FILE = PROJECT_DIR / "data" / "knowledge_graph" / "edges.jsonl"
PASSAGES_FILE = PROJECT_DIR / "data" / "processed" / "clinical_passages.jsonl"
ANSM_PASSAGES_FILE = PROJECT_DIR / "data" / "processed" / "ansm_thesaurus_relevant_interactions.jsonl"
DEFAULT_TESTS = PROJECT_DIR / "data" / "reasoning" / "reasoning_test_questions.json"
DEFAULT_OUTPUT = PROJECT_DIR / "data" / "reasoning" / "reasoning_results.json"

STOPWORDS = {
    "a", "au", "aux", "avec", "ce", "cet", "cette", "de", "des", "du", "en", "est",
    "et", "il", "la", "le", "les", "l", "on", "ou", "par", "peut", "pour", "que", "qui",
    "un", "une", "dans", "sur", "son", "sa", "ses", "se", "ne", "pas", "t", "il",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evidence_scope(edge: dict[str, Any]) -> str | None:
    """Return an explicit scope for clinical relations; never guess a default."""
    properties = edge.get("properties") or {}
    declared = properties.get("evidence_scope")
    if declared:
        return declared
    if edge.get("predicate") == "has_class_interaction" or str(edge.get("subject_id", "")).startswith("class:"):
        return "class_level"
    if str(edge.get("subject_id", "")).startswith("med:") and edge.get("predicate") in {
        "has_indication", "has_contraindication", "has_adverse_effect", "interacts_with",
    }:
        return "medicine_specific"
    return None


def evidence_scope_counts(evidence: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, int]]:
    scopes: dict[str, int] = {}
    statuses: dict[str, int] = {}
    for item in evidence:
        relation = item.get("relation", {})
        scope = relation.get("evidence_scope") or "unspecified"
        status = relation.get("verification_status") or "unspecified"
        scopes[scope] = scopes.get(scope, 0) + 1
        statuses[status] = statuses.get(status, 0) + 1
    return dict(sorted(scopes.items())), dict(sorted(statuses.items()))


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value.casefold()).strip()


def token_set(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", normalize(value)) if token not in STOPWORDS}


def contains_phrase(normalized_text: str, phrase: str) -> bool:
    """Match a normalized keyword/phrase without matching inside another word."""
    return bool(re.search(rf"(?<!\w){re.escape(normalize(phrase))}(?!\w)", normalized_text))


def medicine_matches(question: str, records: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized_question = normalize(question)
    matches: list[dict[str, str]] = []
    for record in records:
        aliases = [record.get("standardized_dci", "")]
        aliases.extend(record.get("search_aliases", []))
        aliases.extend(record.get("search_aliases_normalized", []))
        for alias in aliases:
            alias = str(alias).strip()
            if not alias:
                continue
            normalized_alias = normalize(alias)
            if len(normalized_alias) >= 3 and re.search(rf"(?<!\w){re.escape(normalized_alias)}(?!\w)", normalized_question):
                matches.append({
                    "medicine_id": record["medicine_id"],
                    "standardized_dci": record["standardized_dci"],
                    "matched_alias": alias,
                })
                break
    return matches


def intent_matches(question: str, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score explicit intent cues; ties are kept for safe ambiguity handling."""
    normalized_question = normalize(question)
    matched: list[dict[str, Any]] = []
    for rule in rules:
        matched_keywords = [keyword for keyword in rule["keywords"] if contains_phrase(normalized_question, keyword)]
        if matched_keywords:
            # Intent priority makes explicit interaction wording ("avec", "associer")
            # override broad wording such as "peut-on prendre".
            score = rule.get("intent_priority", 0) + len(matched_keywords)
            matched.append({**rule, "matched_keywords": matched_keywords, "score": score})
    if not matched:
        return []
    highest_score = max(item["score"] for item in matched)
    return [item for item in matched if item["score"] == highest_score]


def context_matches(question: str, context_rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select the most specific declared context from explicit keywords."""
    normalized_question = normalize(question)
    matched: list[dict[str, Any]] = []
    for rule in context_rules:
        keywords = [keyword for keyword in rule["question_keywords"] if contains_phrase(normalized_question, keyword)]
        if keywords:
            matched.append({**rule, "matched_keywords": keywords})
    return sorted(matched, key=lambda rule: (-rule.get("priority", 0), rule["context"]))


def source_excerpt(text: str, label: str, limit: int = 700) -> str:
    """Give readable source context centered on the graph fact where possible."""
    clean_text = re.sub(r"\s+", " ", text).strip()
    if len(clean_text) <= limit:
        return clean_text
    location = normalize(clean_text).find(normalize(label))
    if location < 0:
        return clean_text[:limit].rstrip() + "…"
    start = max(0, location - limit // 3)
    end = min(len(clean_text), start + limit)
    excerpt = clean_text[start:end].strip()
    return ("…" if start else "") + excerpt + ("…" if end < len(clean_text) else "")


def relation_context_match(label: str, edge: dict[str, Any], context_rule: dict[str, Any]) -> dict[str, Any] | None:
    """Match context to this fact, never to a different fact in a shared passage."""
    normalized_label = normalize(label)
    metadata = normalize(json.dumps(edge.get("properties") or {}, ensure_ascii=False))
    for alias in context_rule.get("exact_target_aliases", []):
        if contains_phrase(normalized_label, alias):
            return {"keyword": alias, "match_level": "exact_target", "location": "object_label"}
    for class_label in context_rule.get("accepted_class_labels", []):
        if contains_phrase(normalized_label, class_label):
            return {"keyword": class_label, "match_level": "class_level", "location": "object_label"}
    for keyword in context_rule.get("evidence_keywords", []):
        if contains_phrase(normalized_label, keyword):
            return {"keyword": keyword, "match_level": "relation_label", "location": "object_label"}
        if contains_phrase(metadata, keyword):
            return {"keyword": keyword, "match_level": "relation_metadata", "location": "edge_metadata"}
    return None


def rank_evidence(question: str, edges: list[dict[str, Any]], nodes: dict[str, dict[str, Any]],
                  passages: dict[str, dict[str, Any]], context_rule: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    query_tokens = token_set(question)
    ranked: list[dict[str, Any]] = []
    for edge in edges:
        object_node = nodes[edge["object_id"]]
        label = object_node["label"]
        overlap = sorted(query_tokens & token_set(label))
        evidence = []
        for record in edge.get("evidence", []):
            passage = passages.get(record.get("evidence_passage_id"))
            enriched = dict(record)
            relation_excerpt = (edge.get("properties") or {}).get("evidence_excerpt")
            if passage:
                full_text = passage.get("text", "")
                enriched["supporting_passage_text"] = full_text
                enriched["supporting_passage_excerpt"] = relation_excerpt or source_excerpt(full_text, label)
                enriched["relation_specific_excerpt"] = relation_excerpt
            else:
                enriched["supporting_passage_text"] = None
                enriched["supporting_passage_excerpt"] = None
                enriched["relation_specific_excerpt"] = relation_excerpt
            evidence.append(enriched)
        context_match = relation_context_match(label, edge, context_rule) if context_rule else None
        if context_rule and not context_match:
            continue
        ranked.append({
            "relation": {
                "subject_id": edge["subject_id"],
                "predicate": edge["predicate"],
                "object_id": edge["object_id"],
                "object_label": label,
                "verification_status": edge.get("verification_status"),
                "evidence_scope": evidence_scope(edge),
                "interaction_level": (edge.get("properties") or {}).get("interaction_level"),
                "not_medicine_specific": (edge.get("properties") or {}).get("not_medicine_specific", False),
            },
            "match": {
                "shared_question_terms": overlap,
                "shared_term_count": len(overlap),
                "context": context_rule["context"] if context_rule else None,
                "relation_specific_context_match": context_match,
            },
            "evidence": evidence,
        })
    # More shared question terms first; ties retain deterministic label ordering.
    return sorted(ranked, key=lambda item: (-item["match"]["shared_term_count"], item["relation"]["object_label"]))


def applied_rule(rules_config: dict[str, Any], rule_id: str) -> dict[str, Any]:
    """Return a concise, human-readable record of the explicit rule used."""
    for rule in rules_config.get("reasoning_rules", []):
        if rule.get("id") == rule_id:
            return {
                "id": rule["id"],
                "name": rule["name"],
                "conclusion": rule["conclusion"],
                "status": rule["status"],
            }
    return {"id": rule_id, "name": "Rule not found in rules.json"}


def label_matches_medicine(label: str, medicine: dict[str, str], records: list[dict[str, Any]]) -> bool:
    """True when a graph interaction label explicitly names the other medicine/DCI."""
    record = next((item for item in records if item["medicine_id"] == medicine["medicine_id"]), None)
    aliases = [medicine["standardized_dci"]]
    if record:
        aliases.extend(record.get("search_aliases", []))
        aliases.extend(record.get("search_aliases_normalized", []))
    normalized_label = normalize(label)
    return any(alias and contains_phrase(normalized_label, str(alias)) for alias in aliases)


def explicitly_requests_class_reasoning(question: str) -> bool:
    """Do not silently substitute class evidence for a normal medicine-specific query."""
    normalized = normalize(question)
    return any(contains_phrase(normalized, cue) for cue in [
        "en tant que", "classe therapeutique", "classe", "ains", "anti inflammatoire", "anti-inflammatoire",
    ])


def class_interaction_path(medicine: dict[str, str], edges: list[dict[str, Any]],
                           nodes: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Traverse medicine -> DCI -> class -> parent class -> class interaction.

    This is deliberately a graph traversal, not a text similarity shortcut.  It
    returns the clinical edges plus an auditable path for each resulting fact.
    """
    medicine_node = f"med:{medicine['medicine_id']}"
    dci_edges = [edge for edge in edges if edge["subject_id"] == medicine_node and edge["predicate"] == "has_dci"]
    routes: list[dict[str, Any]] = []
    class_interactions: list[dict[str, Any]] = []
    for dci_edge in dci_edges:
        class_edges = [edge for edge in edges if edge["subject_id"] == dci_edge["object_id"] and edge["predicate"] == "belongs_to_class"]
        for class_edge in class_edges:
            queue: list[tuple[str, list[dict[str, Any]]]] = [(class_edge["object_id"], [dci_edge, class_edge])]
            visited: set[str] = set()
            while queue:
                class_id, path_edges = queue.pop(0)
                if class_id in visited:
                    continue
                visited.add(class_id)
                for clinical_edge in [edge for edge in edges if edge["subject_id"] == class_id and edge["predicate"] == "has_class_interaction"]:
                    if clinical_edge["object_id"] in nodes:
                        class_interactions.append(clinical_edge)
                        routes.append({
                            "clinical_edge_id": clinical_edge.get("edge_id"),
                            "path": [
                                {"from": edge["subject_id"], "predicate": edge["predicate"], "to": edge["object_id"]}
                                for edge in path_edges + [clinical_edge]
                            ],
                        })
                for parent_edge in [edge for edge in edges if edge["subject_id"] == class_id and edge["predicate"] == "is_subclass_of"]:
                    queue.append((parent_edge["object_id"], path_edges + [parent_edge]))
    return class_interactions, routes


def reason(question: str, rules_config: dict[str, Any], medicines: list[dict[str, Any]],
           nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]],
           passages: dict[str, dict[str, Any]]) -> dict[str, Any]:
    trace: list[dict[str, Any]] = [{"step": 1, "action": "receive_question", "question": question}]
    matched_medicines = medicine_matches(question, medicines)
    trace.append({"step": 2, "action": "identify_medicine", "matches": matched_medicines})
    matched_intents = intent_matches(question, rules_config["intent_rules"])
    trace.append({"step": 3, "action": "identify_intent", "matches": [
        {"intent": rule["intent"], "matched_keywords": rule["matched_keywords"], "score": rule["score"], "status": rule["status"]}
        for rule in matched_intents
    ]})
    normalized_question = normalize(question)
    broad_risk_only = (
        len(matched_intents) == 1
        and matched_intents[0]["intent"] == "adverse_effect"
        and matched_intents[0]["matched_keywords"] == ["risque de"]
        and not any(contains_phrase(normalized_question, phrase) for phrase in ["interaction", "avec", "associer", "surdosage", "effet secondaire", "effet indesirable"])
    )
    if len(matched_intents) != 1 or broad_risk_only:
        trace.append({"step": 4, "action": "apply_explicit_rule", "rule_id": "R003", "result": "abstain_uncertain_intent"})
        return {
            "status": "uncertain_intent",
            "message": "No sufficiently specific single clinical intent matches the question.",
            "applied_rule": applied_rule(rules_config, "R003"),
            "trace": trace,
            "evidence": [],
        }

    rule = matched_intents[0]
    is_pair_interaction = rule["intent"] == "interaction" and len(matched_medicines) == 2
    required_cardinality = rule.get("medicine_cardinality", "exactly_one")
    valid_count = len(matched_medicines) == 1 if required_cardinality == "exactly_one" else len(matched_medicines) in {1, 2}
    if not valid_count:
        trace.append({"step": 4, "action": "apply_explicit_rule", "rule_id": "R003", "result": "abstain_invalid_medicine_count", "required_cardinality": required_cardinality})
        return {
            "status": "uncertain_medicine",
            "message": f"The question type '{rule['intent']}' requires {required_cardinality.replace('_', ' ')} identified project medicine(s).",
            "applied_rule": applied_rule(rules_config, "R003"),
            "trace": trace,
            "evidence": [],
        }

    medicine = matched_medicines[0]
    matched_contexts = context_matches(question, rules_config.get("context_rules", []))
    selected_context = matched_contexts[0] if matched_contexts else None
    trace.append({
        "step": 4,
        "action": "identify_context",
        "matches": [
            {"context": item["context"], "matched_keywords": item["matched_keywords"], "priority": item.get("priority", 0)}
            for item in matched_contexts
        ],
        "selected_context": selected_context["context"] if selected_context else None,
    })

    # R004 is intentionally opt-in: a normal medicine question must use its
    # medicine-specific RCP relations.  A class conclusion is used only when
    # the person explicitly asks about the class/AINS mechanism.
    if (
        rule["intent"] == "interaction"
        and len(matched_medicines) == 1
        and explicitly_requests_class_reasoning(question)
    ):
        class_edges, routes = class_interaction_path(medicine, edges, nodes)
        trace.append({
            "step": 5,
            "action": "traverse_multi_hop_class_path",
            "required_path": "Medicine -> DCI -> TherapeuticClass -> parent TherapeuticClass -> class interaction",
            "candidate_class_interaction_count": len(class_edges),
        })
        evidence = rank_evidence(question, class_edges, nodes, passages, selected_context)
        route_by_edge_id = {route["clinical_edge_id"]: route["path"] for route in routes}
        for item in evidence:
            edge = next((candidate for candidate in class_edges if candidate.get("edge_id") == next((route_id for route_id, path in route_by_edge_id.items() if path and path[-1]["to"] == item["relation"]["object_id"]), None)), None)
            if edge:
                item["multi_hop_path"] = route_by_edge_id.get(edge.get("edge_id"), [])
        if not evidence:
            trace.append({"step": 6, "action": "apply_explicit_rule", "rule_id": "R004", "result": "abstain_no_class_matched_evidence"})
            return {
                "status": "no_class_evidence",
                "message": "No source-backed class-level interaction matches the explicit class question. The system abstains; this is not evidence that the combination is safe.",
                "medicine": medicine,
                "intent": rule["intent"],
                "selected_context": selected_context["context"] if selected_context else None,
                "applied_rule": applied_rule(rules_config, "R004"),
                "trace": trace,
                "evidence": [],
            }
        trace.append({"step": 6, "action": "apply_explicit_rule", "rule_id": "R004", "result": "class_level_evidence_found", "evidence_relation_count": len(evidence)})
        distinct_passage_ids = sorted({record.get("evidence_passage_id") for item in evidence for record in item.get("evidence", []) if record.get("evidence_passage_id")})
        scope_counts, status_counts = evidence_scope_counts(evidence)
        return {
            "status": "evidence_found",
            "message": "Class-level ANSM evidence was found through a displayed multi-hop path. It is not medicine-specific RCP evidence and must be presented as class-level information.",
            "medicine": medicine,
            "intent": rule["intent"],
            "selected_relation": "has_class_interaction",
            "selected_context": selected_context["context"] if selected_context else None,
            "applied_rule": applied_rule(rules_config, "R004"),
            "trace": trace,
            "evidence": evidence,
            "evidence_summary": {
                "graph_relations_found": len(evidence),
                "distinct_source_passages_found": len(distinct_passage_ids),
                "evidence_scope_counts": scope_counts,
                "verification_status_counts": status_counts,
                "contains_extracted_not_manually_verified_evidence": any(
                    item.get("relation", {}).get("verification_status") == "extracted_not_manually_verified"
                    for item in evidence
                ),
            },
        }
    wanted_relation = rule["graph_relation"]
    medicine_edges = [
        edge for edge in edges
        if edge["subject_id"] == f"med:{medicine['medicine_id']}"
        and edge["predicate"] == wanted_relation
        and edge["object_id"] in nodes
    ]
    if is_pair_interaction:
        other_medicine = matched_medicines[1]
        reverse_edges = [
            edge for edge in edges
            if edge["subject_id"] == f"med:{other_medicine['medicine_id']}"
            and edge["predicate"] == wanted_relation
            and edge["object_id"] in nodes
        ]
        pair_edges = [
            edge for edge in medicine_edges
            if label_matches_medicine(nodes[edge["object_id"]]["label"], other_medicine, medicines)
        ] + [
            edge for edge in reverse_edges
            if label_matches_medicine(nodes[edge["object_id"]]["label"], medicine, medicines)
        ]
        medicine_edges = pair_edges
    trace.append({
        "step": 5,
        "action": "query_pair_interaction" if is_pair_interaction else "query_graph_relation",
        "medicine_id": medicine["medicine_id"],
        "second_medicine_id": matched_medicines[1]["medicine_id"] if is_pair_interaction else None,
        "relation": wanted_relation,
        "matching_edge_count": len(medicine_edges),
    })
    if not medicine_edges:
        no_evidence_status = "no_pair_interaction_evidence" if is_pair_interaction else "no_graph_evidence"
        no_evidence_message = (
            "No source-backed interaction between these two medicines was found in the available graph. This does not mean the combination is safe."
            if is_pair_interaction else
            f"The rule selected '{wanted_relation}', but the graph has no evidence-backed relation of this type for this medicine yet."
        )
        trace.append({"step": 6, "action": "apply_explicit_rule", "rule_id": "R005" if is_pair_interaction else "R003", "result": f"abstain_{no_evidence_status}"})
        return {
            "status": no_evidence_status,
            "message": no_evidence_message,
            "medicine": medicine,
            "second_medicine": matched_medicines[1] if is_pair_interaction else None,
            "intent": rule["intent"],
            "selected_relation": wanted_relation,
            "applied_rule": applied_rule(rules_config, "R005" if is_pair_interaction else "R003"),
            "trace": trace,
            "evidence": [],
        }

    evidence = rank_evidence(question, medicine_edges, nodes, passages, None if is_pair_interaction else selected_context)
    rule_id = "R005" if is_pair_interaction else ("R006" if rule["intent"] == "interaction" and selected_context else ("R002" if selected_context else "R001"))
    trace.append({"step": 6, "action": "apply_explicit_rule", "rule_id": rule_id, "evidence_relation_count": len(evidence)})
    if selected_context and not evidence:
        trace[-1]["rule_id"] = "R003"
        trace[-1]["result"] = "abstain_no_context_matched_evidence"
        return {
            "status": "no_context_matched_evidence",
            "message": f"The graph has '{wanted_relation}' relations for this medicine, but none matches the explicit context '{selected_context['context']}'.",
            "medicine": medicine,
            "intent": rule["intent"],
            "selected_relation": wanted_relation,
            "selected_context": selected_context["context"],
            "applied_rule": applied_rule(rules_config, "R003"),
            "trace": trace,
            "evidence": [],
        }
    distinct_passage_ids = sorted({
        record.get("evidence_passage_id")
        for item in evidence for record in item.get("evidence", [])
        if record.get("evidence_passage_id")
    })
    distinct_document_ids = sorted({
        record.get("source_document_id")
        for item in evidence for record in item.get("evidence", [])
        if record.get("source_document_id")
    })
    manually_unverified = any(
        item["relation"].get("verification_status") == "extracted_not_manually_verified"
        for item in evidence
    )
    scope_counts, status_counts = evidence_scope_counts(evidence)
    return {
        "status": "evidence_found",
        "message": (
            "Evidence-backed graph relations found, but they are extracted_not_manually_verified and must not be presented as clinically validated facts. "
            "Any future LLM response must use only this evidence packet."
            if manually_unverified else
            "Evidence-backed graph relations found. Any future LLM response must use only this evidence packet."
        ),
        "medicine": medicine,
        "intent": rule["intent"],
        "selected_relation": wanted_relation,
        "selected_context": selected_context["context"] if selected_context else None,
        "applied_rule": applied_rule(rules_config, rule_id),
        "trace": trace,
        "evidence": evidence,
        "evidence_summary": {
            "graph_relations_found": len(evidence),
            "distinct_source_passages_found": len(distinct_passage_ids),
            "distinct_source_documents_found": len(distinct_document_ids),
            "evidence_scope_counts": scope_counts,
            "verification_status_counts": status_counts,
            "contains_extracted_not_manually_verified_evidence": manually_unverified,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--question", help="One French question to route through explicit rules.")
    group.add_argument("--tests", type=Path, help="JSON array of Week 4 reasoning test questions.")
    parser.add_argument("--output", type=Path, help="Optional JSON output path for a test batch.")
    args = parser.parse_args()

    rules_config = read_json(RULES_FILE)
    medicines = read_json(MEDICINES_FILE)["records"]
    nodes = {item["id"]: item for item in read_jsonl(NODES_FILE)}
    edges = read_jsonl(EDGES_FILE)
    passages = {item["passage_id"]: item for item in read_jsonl(PASSAGES_FILE)}
    # The ANSM file is a second, explicitly labelled source scope.  It is used
    # only by class-level graph edges; RCP and ANSM evidence are not merged.
    if ANSM_PASSAGES_FILE.exists():
        passages.update({item["passage_id"]: item for item in read_jsonl(ANSM_PASSAGES_FILE)})

    if args.question:
        print(json.dumps(reason(args.question, rules_config, medicines, nodes, edges, passages), ensure_ascii=False, indent=2))
        return

    tests_path = args.tests if args.tests.is_absolute() else PROJECT_DIR / args.tests
    tests = read_json(tests_path)
    results = []
    for test in tests:
        outcome = reason(test["question"], rules_config, medicines, nodes, edges, passages)
        expected_status = test.get("expected_status")
        expected_rule = test.get("expected_rule")
        outcome_matches = (
            (expected_status is None or outcome.get("status") == expected_status)
            and (expected_rule is None or outcome.get("applied_rule", {}).get("id") == expected_rule)
        )
        results.append({"test_id": test.get("test_id"), "question": test["question"], "expected_intent": test.get("expected_intent"), "expected_medicine_id": test.get("expected_medicine_id"), "expected_status": expected_status, "expected_rule": expected_rule, "purpose": test.get("purpose"), "outcome": outcome, "expected_outcome_matches": outcome_matches})

    scored = [item for item in results if item.get("expected_status") or item.get("expected_rule")]

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rules_file": "data/reasoning/rules.json",
        "test_file": str(tests_path.relative_to(PROJECT_DIR)),
        "evaluation": {
            "k": sum(item["expected_outcome_matches"] for item in scored),
            "n": len(scored),
            "rate": (sum(item["expected_outcome_matches"] for item in scored) / len(scored)) if scored else None,
            "definition": "A result counts when its expected status and expected explicit rule both match; this checks routing/abstention behavior, not clinical truth validation.",
        },
        "results": results,
    }
    output_path = args.output or DEFAULT_OUTPUT
    output_path = output_path if output_path.is_absolute() else PROJECT_DIR / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(results)} reasoning traces to {output_path}")
    if scored:
        print(f"Rule-routing result: {payload['evaluation']['k']}/{payload['evaluation']['n']}")
    for item in results:
        print(f"{item['test_id']}: {item['outcome']['status']}")


if __name__ == "__main__":
    main()
