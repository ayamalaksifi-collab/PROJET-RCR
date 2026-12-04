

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
    normalized_question = normalize(question)
    matched: list[dict[str, Any]] = []
    for rule in rules:
        matched_keywords = [keyword for keyword in rule["keywords"] if contains_phrase(normalized_question, keyword)]
        if matched_keywords:
            matched.append({**rule, "matched_keywords": matched_keywords})
    return matched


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


def rank_evidence(question: str, edges: list[dict[str, Any]], nodes: dict[str, dict[str, Any]],
                  passages: dict[str, dict[str, Any]], context_rule: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    query_tokens = token_set(question)
    ranked: list[dict[str, Any]] = []
    for edge in edges:
        object_node = nodes[edge["object_id"]]
        label = object_node["label"]
        normalized_label = normalize(label)
        context_keywords = context_rule.get("evidence_keywords", []) if context_rule else []
        context_hits = [keyword for keyword in context_keywords if contains_phrase(normalized_label, keyword)]
        if context_rule and not context_hits:
            continue
        overlap = sorted(query_tokens & token_set(label))
        evidence = []
        for record in edge.get("evidence", []):
            passage = passages.get(record.get("evidence_passage_id"))
            enriched = dict(record)
            if passage:
                full_text = passage.get("text", "")
                enriched["supporting_passage_text"] = full_text
                enriched["supporting_passage_excerpt"] = source_excerpt(full_text, label)
            else:
                enriched["supporting_passage_text"] = None
                enriched["supporting_passage_excerpt"] = None
            evidence.append(enriched)
        ranked.append({
            "relation": {
                "subject_id": edge["subject_id"],
                "predicate": edge["predicate"],
                "object_id": edge["object_id"],
                "object_label": label,
                "verification_status": edge.get("verification_status"),
            },
            "match": {
                "shared_question_terms": overlap,
                "shared_term_count": len(overlap),
                "context": context_rule["context"] if context_rule else None,
                "context_evidence_keywords_matched": context_hits,
            },
            "evidence": evidence,
        })
    # More shared question terms first; ties retain deterministic label ordering.
    return sorted(ranked, key=lambda item: (-item["match"]["shared_term_count"], item["relation"]["object_label"]))


def reason(question: str, rules_config: dict[str, Any], medicines: list[dict[str, Any]],
           nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]],
           passages: dict[str, dict[str, Any]]) -> dict[str, Any]:
    trace: list[dict[str, Any]] = [{"step": 1, "action": "receive_question", "question": question}]
    matched_medicines = medicine_matches(question, medicines)
    trace.append({"step": 2, "action": "identify_medicine", "matches": matched_medicines})
    if len(matched_medicines) != 1:
        return {
            "status": "uncertain_medicine",
            "message": "No single medicine could be identified from the known DCI/aliases.",
            "trace": trace,
            "evidence": [],
        }

    matched_intents = intent_matches(question, rules_config["intent_rules"])
    trace.append({"step": 3, "action": "identify_intent", "matches": [
        {"intent": rule["intent"], "matched_keywords": rule["matched_keywords"], "status": rule["status"]}
        for rule in matched_intents
    ]})
    if len(matched_intents) != 1:
        return {
            "status": "uncertain_intent",
            "message": "No single explicit reasoning rule matches the question.",
            "trace": trace,
            "evidence": [],
        }

    medicine = matched_medicines[0]
    rule = matched_intents[0]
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
    wanted_relation = rule["graph_relation"]
    medicine_edges = [
        edge for edge in edges
        if edge["subject_id"] == f"med:{medicine['medicine_id']}"
        and edge["predicate"] == wanted_relation
        and edge["object_id"] in nodes
    ]
    trace.append({
        "step": 5,
        "action": "query_graph_relation",
        "medicine_id": medicine["medicine_id"],
        "relation": wanted_relation,
        "matching_edge_count": len(medicine_edges),
    })
    if not medicine_edges:
        return {
            "status": "no_graph_evidence",
            "message": f"The rule selected '{wanted_relation}', but the graph has no evidence-backed relation of this type for this medicine yet.",
            "medicine": medicine,
            "intent": rule["intent"],
            "selected_relation": wanted_relation,
            "trace": trace,
            "evidence": [],
        }

    evidence = rank_evidence(question, medicine_edges, nodes, passages, selected_context)
    trace.append({"step": 6, "action": "filter_and_return_evidence", "evidence_relation_count": len(evidence)})
    if selected_context and not evidence:
        return {
            "status": "no_context_matched_evidence",
            "message": f"The graph has '{wanted_relation}' relations for this medicine, but none matches the explicit context '{selected_context['context']}'.",
            "medicine": medicine,
            "intent": rule["intent"],
            "selected_relation": wanted_relation,
            "selected_context": selected_context["context"],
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
    return {
        "status": "evidence_found",
        "message": "Evidence-backed graph relations found. Any future LLM response must use only this evidence packet.",
        "medicine": medicine,
        "intent": rule["intent"],
        "selected_relation": wanted_relation,
        "selected_context": selected_context["context"] if selected_context else None,
        "trace": trace,
        "evidence": evidence,
        "evidence_summary": {
            "graph_relations_found": len(evidence),
            "distinct_source_passages_found": len(distinct_passage_ids),
            "distinct_source_documents_found": len(distinct_document_ids),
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

    if args.question:
        print(json.dumps(reason(args.question, rules_config, medicines, nodes, edges, passages), ensure_ascii=False, indent=2))
        return

    tests_path = args.tests if args.tests.is_absolute() else PROJECT_DIR / args.tests
    tests = read_json(tests_path)
    results = []
    for test in tests:
        outcome = reason(test["question"], rules_config, medicines, nodes, edges, passages)
        results.append({"test_id": test.get("test_id"), "question": test["question"], "expected_intent": test.get("expected_intent"), "expected_medicine_id": test.get("expected_medicine_id"), "purpose": test.get("purpose"), "outcome": outcome})

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rules_file": "data/reasoning/rules.json",
        "test_file": str(tests_path.relative_to(PROJECT_DIR)),
        "results": results,
    }
    output_path = args.output or DEFAULT_OUTPUT
    output_path = output_path if output_path.is_absolute() else PROJECT_DIR / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(results)} reasoning traces to {output_path}")
    for item in results:
        print(f"{item['test_id']}: {item['outcome']['status']}")


if __name__ == "__main__":
    main()
