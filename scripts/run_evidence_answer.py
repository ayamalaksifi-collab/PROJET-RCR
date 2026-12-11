"""Create an auditable evidence packet from graph reasoning and hybrid retrieval.

This is an educational prototype. It does not diagnose, prescribe, or decide
whether a medicine combination is safe.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_DIR = Path(__file__).resolve().parents[1]
INDEX_DIR = PROJECT_DIR / "data" / "indexes"
CHUNKS_FILE = PROJECT_DIR / "data" / "processed" / "retrieval_chunks.jsonl"
CLAIMS_FILE = PROJECT_DIR / "data" / "reasoning" / "source_claims.jsonl"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load project module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def numeric_spans(text: str) -> list[str]:
    pattern = r"(?<![\w])\d+(?:[.,]\d+)?(?:er|re|ème|eme|e)?\s*(?:%|mg|g|kg|µg|μg|mcg|ml|l|ui|iu|h|heures?|jours?|semaines?|mois|ans?|années?)?(?!\w)"
    return [re.sub(r"\s+", " ", match.group(0)).strip() for match in re.finditer(pattern, text, re.I)]


def numeric_supported(span: str, source: str) -> bool:
    normalized_span = normalize(span)
    match = re.fullmatch(r"(\d+(?:[.,]\d+)?)(?:\s*(er|re|eme|e))?(?:\s*([a-zµμ%]+))?", normalized_span)
    normalized_source = normalize(source)
    if not match:
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(normalized_span) + r"(?![a-z0-9])", normalized_source))
    number, ordinal, unit = match.groups()
    number_pattern = re.escape(number) + (r"\s*(?:er|re|eme|e)?" if ordinal else "")
    unit_groups = [
        ("week", "weeks", "semaine", "semaines"), ("month", "months", "mois"),
        ("day", "days", "jour", "jours"), ("year", "years", "an", "ans", "annee", "annees"),
        ("hour", "hours", "heure", "heures", "h"), ("mg",), ("g",), ("kg",),
        ("ml",), ("l",), ("%",), ("ui",), ("iu",),
    ]
    if unit:
        aliases = next((group for group in unit_groups if unit in group), (unit,))
        unit_pattern = r"\s*(?:" + "|".join(re.escape(alias) for alias in aliases) + r")"
    else:
        unit_pattern = ""
    return bool(re.search(r"(?<!\d)" + number_pattern + unit_pattern + r"(?![a-z0-9])", normalized_source))


def validate_extract(answer: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
    source_by_id = {str(c.get("citation_id")): str(c.get("text", "")) for c in citations}
    blocked: list[str] = []
    checked: list[str] = []
    blocks = re.findall(r"\[(C\d+)\]\s*(.*?)(?=\n\n\[C\d+\]|\Z)", answer, re.S)
    for citation_id, excerpt in blocks:
        for span in numeric_spans(excerpt):
            checked.append(span)
            if citation_id not in source_by_id or not numeric_supported(span, source_by_id[citation_id]):
                blocked.append(f"[{citation_id}] {span}")
    return {"rule_id": "R007", "passed": not blocked, "numeric_spans": checked, "blocked_spans": blocked}


def validate_generated(answer: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
    source_by_id = {str(c.get("citation_id")): str(c.get("text", "")) for c in citations}
    blocked: list[str] = []
    checked: list[str] = []
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", answer) if part.strip()]
    for sentence in sentences:
        ids = re.findall(r"\[(C\d+)\]", sentence)
        sources = [source_by_id[item] for item in ids if item in source_by_id]
        blocked.extend(f"unknown citation [{item}]" for item in ids if item not in source_by_id)
        if not sources:
            blocked.append(f"uncited sentence: {sentence[:100]}")
            continue
        for span in numeric_spans(re.sub(r"\[C\d+\]", "", sentence)):
            checked.append(span)
            if not any(numeric_supported(span, source) for source in sources):
                blocked.append(f"unsupported number {span}: {sentence[:100]}")
    return {"rule_id": "R007", "passed": not blocked, "numeric_spans": checked,
            "all_sentences_cited": not any(item.startswith("uncited sentence:") for item in blocked),
            "blocked_spans": blocked}


def cited_graph_extract(evidence: list[dict[str, Any]], citations: list[dict[str, Any]]) -> str:
    """Build short, cited extracts from selected graph facts, not whole RCP sections."""
    citation_for_passage = {item.get("passage_id"): item.get("citation_id") for item in citations}
    lines = []
    for fact in evidence:
        relation = fact.get("relation", {})
        source_records = fact.get("evidence", [])
        citation_id = next((citation_for_passage.get(source.get("evidence_passage_id"))
                            for source in source_records
                            if citation_for_passage.get(source.get("evidence_passage_id"))), None)
        if not citation_id:
            continue
        excerpt = next((source.get("relation_specific_excerpt") for source in source_records
                        if source.get("relation_specific_excerpt")), None)
        label = str(relation.get("object_label", "")).strip()
        text = str(excerpt or label).strip()
        if text:
            lines.append(f"[{citation_id}] {text}")
    return "\n".join(lines)


def reconcile_claims(claims: list[dict[str, Any]], medicine_id: str,
                     fact_types: set[str], source_registry: dict[str, dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    incomplete: list[dict[str, Any]] = []
    for claim in claims:
        mid = str(claim.get("medicine_id", ""))
        fact = normalize(str(claim.get("fact_type", ""))).strip()
        if mid != medicine_id or fact not in fact_types:
            continue
        claim_key = normalize(str(claim.get("claim_key", ""))).strip()
        source = source_registry.get(str(claim.get("source_id", "")))
        rank = claim.get("authority_rank")
        valid = (bool(claim_key) and bool(claim.get("value_key") or claim.get("value")) and bool(source)
                 and isinstance(rank, (int, float)) and rank == source.get("authority_rank")
                 and bool(claim.get("source_url")) and bool(claim.get("source_excerpt"))
                 and claim.get("review_status") == "manually_reviewed")
        if not valid:
            incomplete.append({"source_id": claim.get("source_id"), "fact_type": fact,
                               "reason": "Claim needs a registry-matched authority rank, source URL and excerpt, and manual review status."})
            continue
        groups.setdefault((mid, fact, claim_key), []).append(claim)

    conflicts: list[dict[str, Any]] = []
    reviewed_groups: list[dict[str, Any]] = []
    for (mid, fact, claim_key), items in groups.items():
        distinct_sources = {str(item["source_id"]) for item in items}
        if len(distinct_sources) < 2:
            incomplete.append({"medicine_id": mid, "fact_type": fact, "claim_key": claim_key,
                               "reason": "At least two distinct reviewed sources for this claim are required."})
            continue
        value_keys = {str(item.get("value_key") or normalize(str(item.get("value", "")))) for item in items}
        source_summary = [{"source_id": item["source_id"], "source_title": item["source_title"],
                           "source_url": item["source_url"], "authority_rank": item["authority_rank"],
                           "value": item.get("value"), "source_date": item.get("source_date")}
                          for item in items]
        reviewed_groups.append({"medicine_id": mid, "fact_type": fact, "claim_key": claim_key,
                                "source_count": len(distinct_sources), "sources": source_summary,
                                "assessment": "conflict" if len(value_keys) > 1 else "consistent"})
        if len(value_keys) < 2:
            continue
        highest = max(item["authority_rank"] for item in items)
        highest_ranked = [item for item in items if item["authority_rank"] == highest]
        preferred = highest_ranked[0] if len(highest_ranked) == 1 else None
        conflicts.append({"medicine_id": mid, "fact_type": fact, "claim_key": claim_key, "statements": items,
                          "authority_rank_available": True, "authority_tie": len(highest_ranked) > 1,
                          "preferred_statement": preferred})

    if conflicts:
        status = "conflict_found"
    elif reviewed_groups and not incomplete:
        status = "reviewed_no_conflict"
    elif reviewed_groups:
        status = "partially_assessed"
    else:
        status = "not_assessable_missing_comparable_ranked_sources"
    return {"rule_id": "R008", "status": status, "conflicts": conflicts,
            "reviewed_groups": reviewed_groups, "incomplete_annotations": incomplete,
            "note": "Assessment is limited to manually reviewed claims for this medicine and fact type; it does not establish global absence of conflicts."}


def hybrid_retrieve(question: str, medicine_id: str, top_k: int) -> list[dict[str, Any]]:
    bm25_path = INDEX_DIR / "clinical_bm25_index.json"
    if not CHUNKS_FILE.exists() or not bm25_path.exists():
        return []
    chunks = read_jsonl(CHUNKS_FILE)
    bm25_module = load_module("project_bm25", PROJECT_DIR / "scripts" / "build_bm25_index.py")
    bm25_results = bm25_module.query(read_json(bm25_path), chunks, question, max(top_k * 8, 30), medicine_id)
    semantic_results: list[dict[str, Any]] = []
    vector_files = [INDEX_DIR / "clinical_embeddings.npy", INDEX_DIR / "clinical_embedding_metadata.jsonl",
                    INDEX_DIR / "clinical_embedding_index_metadata.json"]
    if all(path.exists() for path in vector_files):
        try:
            semantic_module = load_module("project_semantic", PROJECT_DIR / "scripts" / "build_semantic_index.py")
            model = semantic_module.load_model()
            vectors, vector_chunks, _ = semantic_module.load_index()
            semantic_results = semantic_module.semantic_query(model, vectors, vector_chunks, question,
                                                               max(top_k * 8, 30), medicine_id)
        except (ImportError, OSError, RuntimeError, ValueError):
            # BM25 remains available when the local semantic model cannot load.
            semantic_results = []
    fused: dict[str, dict[str, Any]] = {}
    for method, results in (("bm25_rank", bm25_results), ("semantic_rank", semantic_results)):
        for item in results:
            entry = fused.setdefault(item["retrieval_chunk_id"], {"item": item, "rrf": 0.0,
                                                                  "bm25_rank": None, "semantic_rank": None})
            entry["rrf"] += 1 / (60 + item["rank"])
            entry[method] = item["rank"]
    ordered = sorted(fused.values(), key=lambda item: (-item["rrf"], item["item"]["retrieval_chunk_id"]))
    output = []
    for rank, entry in enumerate(ordered[:top_k], 1):
        item = dict(entry["item"])
        item.update({"rank": rank, "rrf_score": round(entry["rrf"], 8),
                     "bm25_rank": entry["bm25_rank"], "semantic_rank": entry["semantic_rank"]})
        output.append(item)
    return output


def generate_answer(question: str, citations: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    try:
        import requests
        from dotenv import load_dotenv
    except ImportError as exc:
        raise RuntimeError("Install the project dependencies with: py -m pip install -r requirements.txt") from exc
    load_dotenv(PROJECT_DIR / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing from .env; add GROQ_API_KEY=your_key (do not share it).")
    evidence = [{key: item.get(key) for key in ("citation_id", "section", "page_start", "page_end",
                                                   "verification_status", "evidence_scope", "text")}
                for item in citations]
    system = (
        "Reformulate only the supplied evidence for an educational prototype, not medical advice. "
        "Answer in the same language as the user's question. Preserve the source meaning and units. "
        "Do not diagnose, prescribe, judge safety, or add facts, numbers, units, doses, ages, durations, "
        "or recommendations absent from evidence. Cite every sentence with provided IDs like [C1]. "
        "Call extracted_not_manually_verified material an unverified extracted candidate. Call class_level "
        "material class-level. Return only the answer text."
    )
    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": json.dumps({"question": question, "evidence": evidence}, ensure_ascii=False)}],
                  "temperature": 0, "max_tokens": 500}, timeout=60)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Groq request failed: {exc}") from exc
    payload = response.json()
    return payload["choices"][0]["message"]["content"].strip(), {
        "provider": "Groq", "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "usage": payload.get("usage", {})}


def run(question: str, top_k: int = 5, use_llm: bool = False) -> dict[str, Any]:
    reasoner = load_module("project_reasoner", PROJECT_DIR / "scripts" / "run_graph_reasoning.py")
    rules = reasoner.read_json(reasoner.RULES_FILE)
    medicines = reasoner.read_json(reasoner.MEDICINES_FILE)["records"]
    nodes = {item["id"]: item for item in reasoner.read_jsonl(reasoner.NODES_FILE)}
    edges = reasoner.read_jsonl(reasoner.EDGES_FILE)
    passages = {item["passage_id"]: item for item in reasoner.read_jsonl(reasoner.PASSAGES_FILE)}
    if reasoner.ANSM_PASSAGES_FILE.exists():
        passages.update({item["passage_id"]: item for item in reasoner.read_jsonl(reasoner.ANSM_PASSAGES_FILE)})
    outcome = reasoner.reason(question, rules, medicines, nodes, edges, passages)
    packet: dict[str, Any] = {
        "schema_version": "1.0", "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "question": question, "reasoning": outcome,
        "retrieval": {"method": "BM25 + semantic RRF", "status": "skipped_until_graph_evidence_found", "results": []},
        "citations": [], "answer_excerpt": None,
        "numeric_validation": {"rule_id": "R007", "passed": True, "numeric_spans": [], "blocked_spans": []},
        "source_conflict_review": {"rule_id": "R008", "status": "not_assessable_missing_claim_annotations",
                                   "conflicts": [], "note": "Add reviewed source claims and authority ranks before resolving conflicts."},
        "answer_generation": {"mode": "extractive", "generated": False},
        "safety_note": "Educational prototype only. Not a diagnosis, prescription, or safety decision."}
    if outcome.get("status") != "evidence_found":
        packet["answer_excerpt"] = "Insufficient matching source-backed graph evidence; abstain."
        return packet

    medicine_id = (outcome.get("medicine") or {}).get("medicine_id")
    retrieved = hybrid_retrieve(question, medicine_id, top_k) if medicine_id else []
    packet["retrieval"] = {"method": "BM25 + semantic RRF" if retrieved else "BM25 fallback/unavailable",
                           "status": "retrieved" if retrieved else "no_retrieval_results", "results": retrieved}
    citations: list[dict[str, Any]] = []
    seen: set[str] = set()
    for relation in outcome.get("evidence", []):
        rel = relation.get("relation", {})
        for source in relation.get("evidence", []):
            pid = source.get("evidence_passage_id")
            text = source.get("supporting_passage_text") or source.get("supporting_passage_excerpt")
            if not pid or pid in seen or not text:
                continue
            seen.add(pid)
            citations.append({"citation_id": f"C{len(citations) + 1}", "passage_id": pid,
                              "source_document_id": source.get("source_document_id"),
                              "source_type": source.get("source_type"), "section": source.get("section"),
                              "page_start": source.get("page_start"), "page_end": source.get("page_end"),
                              "verification_status": rel.get("verification_status"),
                              "evidence_scope": rel.get("evidence_scope"), "text": text})
    for item in retrieved:
        pid = item.get("parent_passage_id") or item.get("retrieval_chunk_id")
        if pid in seen:
            continue
        seen.add(pid)
        citations.append({"citation_id": f"C{len(citations) + 1}", "passage_id": pid,
                          "source_document_id": item.get("source_document_id"), "section": item.get("section"),
                          "page_start": item.get("page_start"), "page_end": item.get("page_end"),
                          "verification_status": item.get("verification_status"),
                          "evidence_scope": "medicine_specific" if item.get("medicine_id") else None,
                          "citation_role": "retrieval_only_context",
                          "text": item.get("text"), "retrieval_only": True})
    graph_citations = [item for item in citations if not item.get("retrieval_only")]
    answer = cited_graph_extract(outcome.get("evidence", []), graph_citations)
    validation = validate_extract(answer, citations)
    packet["citations"] = citations
    packet["numeric_validation"] = validation
    packet["answer_excerpt"] = answer if validation["passed"] else None
    if not validation["passed"]:
        packet["answer_blocked_reason"] = "R007 blocked unsupported numeric text."

    if CLAIMS_FILE.exists():
        target_facts = {normalize(str(outcome.get("selected_relation", ""))), normalize(str(outcome.get("intent", "")))}
        registry_file = PROJECT_DIR / "data" / "sources" / "source_registry.json"
        source_registry = {item["source_id"]: item for item in read_json(registry_file).get("sources", [])}
        conflict_result = reconcile_claims(read_jsonl(CLAIMS_FILE), medicine_id,
                                           {fact for fact in target_facts if fact}, source_registry)
        packet["source_conflict_review"] = conflict_result
        if conflict_result["conflicts"]:
            disclosures = []
            for conflict in conflict_result["conflicts"]:
                parts = []
                for statement in conflict["statements"]:
                    pid = statement.get("passage_id")
                    passage = passages.get(pid, {})
                    source_text = passage.get("text") or statement.get("source_excerpt", "")
                    cid = f"C{len(citations) + 1}"
                    citations.append({"citation_id": cid, "passage_id": pid,
                                      "source_document_id": statement.get("source_document_id") or passage.get("source_document_id"),
                                      "source_id": statement.get("source_id"),
                                      "source_title": statement.get("source_title"),
                                      "source_url": statement.get("source_url"),
                                      "authority_rank": statement.get("authority_rank"),
                                      "section": passage.get("section"), "page_start": passage.get("page_start"),
                                      "page_end": passage.get("page_end"), "text": source_text})
                    statement["citation_id"] = cid
                    parts.append(f"[{cid}] {statement.get('value', '')} — {statement.get('source_title')} (authority rank {statement['authority_rank']})")
                disclosures.append(f"Sources differ on {conflict['fact_type']}:\n\n" + "\n\n".join(parts))
            preferred = next((c.get("preferred_statement") for c in conflict_result["conflicts"] if c.get("preferred_statement")), None)
            if preferred and preferred.get("citation_id"):
                disclosures.append(f"Preferred by configured authority ranking: [{preferred['citation_id']}].")
            disclosure = "\n\n".join(disclosures)
            conflict_validation = validate_extract(disclosure, citations)
            packet["citations"] = citations
            packet["numeric_validation"] = conflict_validation
            packet["answer_excerpt"] = disclosure if conflict_validation["passed"] else None
            if not conflict_validation["passed"]:
                packet["answer_blocked_reason"] = "R007 blocked a source-conflict number not supported by its citation."

    if use_llm and packet.get("answer_excerpt") and not packet["source_conflict_review"].get("conflicts"):
        graph_citations = [item for item in citations if not item.get("retrieval_only")]
        generated, metadata = generate_answer(question, graph_citations)
        draft_validation = validate_generated(generated, graph_citations)
        packet["answer_generation"] = {"mode": "groq", "generated": True,
                                       "draft_validation": draft_validation, **metadata}
        if draft_validation["passed"]:
            packet["numeric_validation"] = draft_validation
            packet["answer_excerpt"] = generated
        else:
            # Fail closed on model text, but preserve a directly cited graph label
            # as a safe extractive fallback so a missing model citation does not
            # erase the source-backed result.
            fallback = cited_graph_extract(outcome.get("evidence", []), graph_citations)
            fallback_validation = validate_generated(fallback, graph_citations)
            packet["answer_generation"]["fallback_used"] = fallback_validation["passed"]
            packet["numeric_validation"] = fallback_validation
            packet["answer_excerpt"] = fallback if fallback_validation["passed"] else None
            if not fallback_validation["passed"]:
                packet["answer_blocked_reason"] = "Generated text failed citation/R007 validation and no cited extractive fallback passed."
    return packet


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", required=True, help="Question to route through graph rules and retrieval.")
    parser.add_argument("--top-k", type=int, default=5, help="Number of hybrid retrieval candidates.")
    parser.add_argument("--generate", action="store_true", help="Optional Groq reformulation; requires GROQ_API_KEY in .env.")
    parser.add_argument("--output", type=Path, help="Optional JSON output path; otherwise print the packet.")
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be positive")
    packet = run(args.question, args.top_k, args.generate)
    serialized = json.dumps(packet, ensure_ascii=False, indent=2)
    if args.output:
        target = args.output if args.output.is_absolute() else PROJECT_DIR / args.output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(serialized + "\n", encoding="utf-8")
        print(f"Saved evidence packet to {target}")
    else:
        print(serialized)


if __name__ == "__main__":
    main()
