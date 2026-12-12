"""Unified, auditable evidence-answer pipeline for Pharmeazor.

Routes each question through four explicit safety-gated tiers:
1. identity_nomenclature: structured identity & Algerian registration facts
   from medicines_cleaned.json + nomenclature_working.json.
2. graph_evidence: explicit knowledge-graph reasoning (R001-R006) plus
   supplemental hybrid retrieval context.
3. hybrid_retrieval_fallback: BM25 + semantic RRF fallback strictly for
   recognized single-medicine clinical coverage gaps (e.g., posology 4.2,
   precautions 4.4, adverse effects 4.8, storage 6.4, or context wording gaps).
4. abstention: mandatory fail-closed refusal for missing/ambiguous medicine,
   out-of-scope prescribing queries, vague broad-risk queries, or unverified
   pair/class interactions.

All displayed answers pass R007 (citation & numeric/unit validation) and R008
(authority-ranked source conflict review when annotations exist).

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
NOMENCLATURE_FILE = PROJECT_DIR / "data" / "processed" / "nomenclature_working.json"
CLAIMS_FILE = PROJECT_DIR / "data" / "reasoning" / "source_claims.jsonl"
REGISTRY_FILE = PROJECT_DIR / "data" / "sources" / "source_registry.json"

IDENTITY_CUES = (
    "dci", "denomination commune", "substance active", "principe actif",
    "meme substance", "equivalent", "equivalents", "correspond",
    "nom commercial", "specialite",
)
NOMENCLATURE_CUES = (
    "forme pharmaceutique", "formes pharmaceutiques", "formes", "dosage",
    "dosages", "presentation", "presentations", "enregistre", "enregistree",
    "enregistres", "enregistrees", "algerie", "nomenclature",
    "code d enregistrement", "commercialise", "commercialises",
)
OUT_OF_SCOPE_ADVICE_CUES = (
    "quel medicament", "que dois je prendre", "que prendre",
    "dois je prendre", "a quelle dose", "quelle dose prendre",
    "me conseillez", "recommandez",
)

# Fallback clinical section intents that are present in RCP/leaflet passages
# but not yet modeled as knowledge-graph relations.
FALLBACK_CLINICAL_INTENTS: tuple[dict[str, Any], ...] = (
    {
        "intent": "posology_administration",
        "section_prefixes": ("4.2",),
        "keywords": (
            "posologie", "dose maximale", "doses", "comprime", "comprimes",
            "gelule", "gelules", "par jour", "par prise", "renouveler",
            "duree maximale", "duree du traitement", "administration",
            "comment prendre", "combien de", "heures", "voie d administration",
        ),
    },
    {
        "intent": "precautions_warnings",
        "section_prefixes": ("4.4", "4.6", "4.7"),
        "keywords": (
            "precaution", "precautions", "mise en garde", "mises en garde",
            "surveillance", "conduire", "conduite", "vehicule", "machines",
            "grossesse", "allaitement", "fertilite", "vigilance",
        ),
    },
    {
        "intent": "adverse_effect",
        "section_prefixes": ("4.8",),
        "keywords": (
            "effet indesirable", "effets indesirables",
            "effet secondaire", "effets secondaires",
        ),
    },
    {
        "intent": "overdose_pharmacokinetics",
        "section_prefixes": ("4.9", "5.1", "5.2"),
        "keywords": (
            "surdosage", "intoxication", "demi vie", "demi-vie",
            "pharmacocinetique", "elimination", "metabolisme",
        ),
    },
    {
        "intent": "storage_conservation",
        "section_prefixes": ("6.3", "6.4"),
        "keywords": (
            "conserver", "conservation", "entreposer", "temperature",
            "duree de conservation", "peremption", "stockage",
        ),
    },
)

TITLE_HEADER_SECTIONS = {
    "1. denomination du medicament",
    "1. denomination du medicament +",
}

_ENGINE_CACHE: UnifiedEvidenceEngine | None = None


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
    text = unicodedata.normalize("NFKD", (text or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(normalized_text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(normalize(phrase))}(?!\w)", normalized_text))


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
    blocks = re.findall(r"\[(C\d+)\]\s*(.*?)(?=\n+\[C\d+\]|\Z)", answer, re.S)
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
    return {
        "rule_id": "R007",
        "passed": not blocked,
        "numeric_spans": checked,
        "all_sentences_cited": not any(item.startswith("uncited sentence:") for item in blocked),
        "blocked_spans": blocked,
    }


def cited_graph_extract(evidence: list[dict[str, Any]], citations: list[dict[str, Any]]) -> str:
    """Build short, cited extracts from selected graph facts, not whole RCP sections."""
    citation_for_passage = {item.get("passage_id"): item.get("citation_id") for item in citations}
    lines = []
    for fact in evidence:
        relation = fact.get("relation", {})
        source_records = fact.get("evidence", [])
        citation_id = next(
            (
                citation_for_passage.get(source.get("evidence_passage_id"))
                for source in source_records
                if citation_for_passage.get(source.get("evidence_passage_id"))
            ),
            None,
        )
        if not citation_id:
            continue
        excerpt = next(
            (source.get("relation_specific_excerpt") for source in source_records if source.get("relation_specific_excerpt")),
            None,
        )
        label = str(relation.get("object_label", "")).strip()
        text = str(excerpt or label).strip()
        if text:
            lines.append(f"[{citation_id}] {text}")
    return "\n\n".join(lines)


def cited_retrieval_extract(citations: list[dict[str, Any]], limit: int = 3) -> str:
    """Build concise cited excerpts from fallback retrieval passages."""
    lines = []
    for citation in citations[:limit]:
        cid = citation.get("citation_id")
        text = re.sub(r"\s+", " ", str(citation.get("text", ""))).strip()
        if cid and text:
            lines.append(f"[{cid}] {text}")
    return "\n\n".join(lines)


def reconcile_claims(
    claims: list[dict[str, Any]],
    medicine_id: str,
    fact_types: set[str],
    source_registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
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
        valid = (
            bool(claim_key)
            and bool(claim.get("value_key") or claim.get("value"))
            and bool(source)
            and isinstance(rank, (int, float))
            and rank == source.get("authority_rank")
            and bool(claim.get("source_url"))
            and bool(claim.get("source_excerpt"))
            and claim.get("review_status") == "manually_reviewed"
        )
        if not valid:
            incomplete.append(
                {
                    "source_id": claim.get("source_id"),
                    "fact_type": fact,
                    "reason": "Claim needs a registry-matched authority rank, source URL and excerpt, and manual review status.",
                }
            )
            continue
        groups.setdefault((mid, fact, claim_key), []).append(claim)

    conflicts: list[dict[str, Any]] = []
    reviewed_groups: list[dict[str, Any]] = []
    for (mid, fact, claim_key), items in groups.items():
        distinct_sources = {str(item["source_id"]) for item in items}
        if len(distinct_sources) < 2:
            incomplete.append(
                {
                    "medicine_id": mid,
                    "fact_type": fact,
                    "claim_key": claim_key,
                    "reason": "At least two distinct reviewed sources for this claim are required.",
                }
            )
            continue
        value_keys = {str(item.get("value_key") or normalize(str(item.get("value", "")))) for item in items}
        source_summary = [
            {
                "source_id": item["source_id"],
                "source_title": item["source_title"],
                "source_url": item["source_url"],
                "authority_rank": item["authority_rank"],
                "value": item.get("value"),
                "source_date": item.get("source_date"),
            }
            for item in items
        ]
        reviewed_groups.append(
            {
                "medicine_id": mid,
                "fact_type": fact,
                "claim_key": claim_key,
                "source_count": len(distinct_sources),
                "sources": source_summary,
                "assessment": "conflict" if len(value_keys) > 1 else "consistent",
            }
        )
        if len(value_keys) < 2:
            continue
        highest = max(item["authority_rank"] for item in items)
        highest_ranked = [item for item in items if item["authority_rank"] == highest]
        preferred = highest_ranked[0] if len(highest_ranked) == 1 else None
        conflicts.append(
            {
                "medicine_id": mid,
                "fact_type": fact,
                "claim_key": claim_key,
                "statements": items,
                "authority_rank_available": True,
                "authority_tie": len(highest_ranked) > 1,
                "preferred_statement": preferred,
            }
        )

    if conflicts:
        status = "conflict_found"
    elif reviewed_groups and not incomplete:
        status = "reviewed_no_conflict"
    elif reviewed_groups:
        status = "partially_assessed"
    else:
        status = "not_assessable_missing_comparable_ranked_sources"
    return {
        "rule_id": "R008",
        "status": status,
        "conflicts": conflicts,
        "reviewed_groups": reviewed_groups,
        "incomplete_annotations": incomplete,
        "note": "Assessment is limited to manually reviewed claims for this medicine and fact type; it does not establish global absence of conflicts.",
    }


def generate_answer(question: str, citations: list[dict[str, Any]], tier_note: str = "") -> tuple[str, dict[str, Any]]:
    try:
        import requests
        from dotenv import load_dotenv
    except ImportError as exc:
        raise RuntimeError("Install the project dependencies with: py -m pip install -r requirements.txt") from exc
    load_dotenv(PROJECT_DIR / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing from .env; add GROQ_API_KEY=your_key (do not share it).")
    evidence = [
        {
            key: item.get(key)
            for key in (
                "citation_id",
                "citation_role",
                "section",
                "page_start",
                "page_end",
                "verification_status",
                "evidence_scope",
                "text",
            )
            if item.get(key) is not None
        }
        for item in citations
    ]
    system = (
        "Reformulate only the supplied evidence for an educational prototype, not medical advice. "
        "Answer in the same language as the user's question. Preserve the source meaning and units. "
        "Do not diagnose, prescribe, judge safety, or add facts, numbers, units, doses, ages, durations, "
        "or recommendations absent from evidence. Cite every sentence with provided IDs like [C1]. "
        "Call extracted_not_manually_verified material an unverified extracted candidate. "
        "Call retrieval_only_unverified_passage material an unverified retrieved source excerpt. "
        "Call class_level material class-level. Return only the answer text."
    )
    if tier_note:
        system = f"{system} Context note: {tier_note}"
    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps({"question": question, "evidence": evidence}, ensure_ascii=False)},
                ],
                "temperature": 0,
                "max_tokens": 500,
            },
            timeout=60,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Groq request failed: {exc}") from exc
    payload = response.json()
    return payload["choices"][0]["message"]["content"].strip(), {
        "provider": "Groq",
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "usage": payload.get("usage", {}),
    }


def detect_fallback_intent(question: str) -> dict[str, Any] | None:
    """Detect clinical RCP/leaflet intents outside current graph coverage."""
    normalized_question = normalize(question)
    best: dict[str, Any] | None = None
    best_score = 0
    for item in FALLBACK_CLINICAL_INTENTS:
        hits = [kw for kw in item["keywords"] if contains_phrase(normalized_question, kw)]
        if hits and len(hits) > best_score:
            best_score = len(hits)
            best = {**item, "matched_keywords": hits}
    return best


def is_identity_nomenclature_query(question: str, rules_config: dict[str, Any]) -> tuple[bool, bool]:
    """Return (is_identity_or_nomenclature, wants_algeria_nomenclature) when no clinical intent is asked."""
    normalized_question = normalize(question)
    wants_identity = any(contains_phrase(normalized_question, cue) for cue in IDENTITY_CUES)
    wants_nomenclature = any(contains_phrase(normalized_question, cue) for cue in NOMENCLATURE_CUES)
    if not (wants_identity or wants_nomenclature):
        return False, False
    has_graph_clinical_cue = any(
        contains_phrase(normalized_question, kw)
        for rule in rules_config.get("intent_rules", [])
        for kw in rule.get("keywords", [])
    )
    has_fallback_clinical_cue = detect_fallback_intent(question) is not None
    # Note: "dosage" in French can mean product strength in nomenclature questions
    # (e.g. "quels dosages sont enregistres"), so exclude it unless clinical cues appear.
    clinical_context_cues = ("grossesse", "allaitement", "insuffisance", "enfant", "adolescent")
    has_clinical_context = any(contains_phrase(normalized_question, cue) for cue in clinical_context_cues)
    if has_graph_clinical_cue or has_fallback_clinical_cue or has_clinical_context:
        return False, False
    return True, wants_nomenclature


def expand_query_from_rules(question: str, rules_config: dict[str, Any]) -> str:
    """Use rules.json context_rules to add domain synonyms without test-specific hardcoding."""
    normalized_question = normalize(question)
    extras: list[str] = []
    for rule in rules_config.get("context_rules", []):
        if any(contains_phrase(normalized_question, kw) for kw in rule.get("question_keywords", [])):
            for kw in rule.get("evidence_keywords", []):
                if kw and kw not in normalized_question and kw not in extras:
                    extras.append(kw)
    return f"{question} {' '.join(extras)}".strip() if extras else question


class UnifiedEvidenceEngine:
    """Cached, preloaded four-tier clinical & regulatory evidence pipeline."""

    def __init__(self) -> None:
        self.reasoner = load_module("project_reasoner", PROJECT_DIR / "scripts" / "run_graph_reasoning.py")
        self.rules = read_json(self.reasoner.RULES_FILE)
        self.medicines = read_json(self.reasoner.MEDICINES_FILE)["records"]
        self.medicine_by_id = {rec["medicine_id"]: rec for rec in self.medicines}
        self.nomenclature_records = (
            read_json(NOMENCLATURE_FILE).get("records", []) if NOMENCLATURE_FILE.exists() else []
        )
        self.nodes = {item["id"]: item for item in read_jsonl(self.reasoner.NODES_FILE)}
        self.edges = read_jsonl(self.reasoner.EDGES_FILE)
        self.passages = {item["passage_id"]: item for item in read_jsonl(self.reasoner.PASSAGES_FILE)}
        if self.reasoner.ANSM_PASSAGES_FILE.exists():
            self.passages.update({item["passage_id"]: item for item in read_jsonl(self.reasoner.ANSM_PASSAGES_FILE)})

        self.claims = read_jsonl(CLAIMS_FILE) if CLAIMS_FILE.exists() else []
        self.source_registry = (
            {item["source_id"]: item for item in read_json(REGISTRY_FILE).get("sources", [])}
            if REGISTRY_FILE.exists()
            else {}
        )

        self.chunks: list[dict[str, Any]] = read_jsonl(CHUNKS_FILE) if CHUNKS_FILE.exists() else []
        self.bm25_module = None
        self.bm25_index: dict[str, Any] | None = None
        bm25_path = INDEX_DIR / "clinical_bm25_index.json"
        if self.chunks and bm25_path.exists():
            self.bm25_module = load_module("project_bm25", PROJECT_DIR / "scripts" / "build_bm25_index.py")
            self.bm25_index = read_json(bm25_path)

        self.semantic_module = None
        self.semantic_model = None
        self.semantic_vectors = None
        self.semantic_chunks = None
        vector_files = (
            INDEX_DIR / "clinical_embeddings.npy",
            INDEX_DIR / "clinical_embedding_metadata.jsonl",
            INDEX_DIR / "clinical_embedding_index_metadata.json",
        )
        if all(path.exists() for path in vector_files):
            try:
                self.semantic_module = load_module("project_semantic", PROJECT_DIR / "scripts" / "build_semantic_index.py")
                self.semantic_model = self.semantic_module.load_model()
                self.semantic_vectors, self.semantic_chunks, _ = self.semantic_module.load_index()
            except (ImportError, OSError, RuntimeError, ValueError):
                self.semantic_model = None
                self.semantic_vectors = None
                self.semantic_chunks = None

    def hybrid_retrieve(
        self,
        question: str,
        medicine_id: str,
        top_k: int,
        preferred_section_prefixes: tuple[str, ...] = (),
    ) -> list[dict[str, Any]]:
        """Run filtered BM25 + semantic RRF retrieval while suppressing title-header noise."""
        if not self.bm25_module or not self.bm25_index or not self.chunks:
            return []
        expanded_query = expand_query_from_rules(question, self.rules)
        candidate_k = max(top_k * 12, 50)
        bm25_results = self.bm25_module.query(self.bm25_index, self.chunks, expanded_query, candidate_k, medicine_id)
        semantic_results: list[dict[str, Any]] = []
        if self.semantic_module and self.semantic_model is not None and self.semantic_vectors is not None:
            try:
                semantic_results = self.semantic_module.semantic_query(
                    self.semantic_model,
                    self.semantic_vectors,
                    self.semantic_chunks,
                    question,
                    candidate_k,
                    medicine_id,
                )
            except (RuntimeError, ValueError):
                semantic_results = []

        fused: dict[str, dict[str, Any]] = {}
        for method, results in (("bm25_rank", bm25_results), ("semantic_rank", semantic_results)):
            for item in results:
                section_norm = normalize(str(item.get("section", "")))
                if section_norm in TITLE_HEADER_SECTIONS:
                    continue
                chunk_id = item["retrieval_chunk_id"]
                entry = fused.setdefault(
                    chunk_id,
                    {"item": item, "rrf": 0.0, "bm25_rank": None, "semantic_rank": None, "section_boost": 0.0},
                )
                entry["rrf"] += 1.0 / (60 + item["rank"])
                entry[method] = item["rank"]
                if preferred_section_prefixes and any(
                    section_norm.startswith(prefix) for prefix in preferred_section_prefixes
                ):
                    entry["section_boost"] = 0.004

        ordered = sorted(
            fused.values(),
            key=lambda entry: (-(entry["rrf"] + entry["section_boost"]), entry["item"]["retrieval_chunk_id"]),
        )
        # Keep distinct parent passages first so one long section does not crowd out others.
        selected: list[dict[str, Any]] = []
        seen_parents: set[str] = set()
        deferred: list[dict[str, Any]] = []
        for entry in ordered:
            parent_id = str(entry["item"].get("parent_passage_id") or entry["item"]["retrieval_chunk_id"])
            if parent_id not in seen_parents:
                seen_parents.add(parent_id)
                selected.append(entry)
            else:
                deferred.append(entry)
            if len(selected) >= top_k:
                break
        if len(selected) < top_k:
            selected.extend(deferred[: top_k - len(selected)])

        output = []
        for rank, entry in enumerate(selected[:top_k], 1):
            item = dict(entry["item"])
            item.update(
                {
                    "rank": rank,
                    "rrf_score": round(entry["rrf"] + entry["section_boost"], 8),
                    "bm25_rank": entry["bm25_rank"],
                    "semantic_rank": entry["semantic_rank"],
                }
            )
            output.append(item)
        return output

    def _nomenclature_rows(self, medicine_ids: set[str], limit: int = 12) -> list[dict[str, Any]]:
        current_rows = []
        for record in self.nomenclature_records:
            candidate_ids = {item["medicine_id"] for item in record.get("medicine_candidates", [])}
            approved = record.get("review_status") == "approved"
            usable_match = record.get("match_status") == "matched" or approved
            if (
                medicine_ids.intersection(candidate_ids)
                and record.get("worksheet") == "Nomenclature Aout 2026"
                and usable_match
            ):
                current_rows.append(record)
        current_rows.sort(
            key=lambda row: (
                row.get("commercial_name_raw") or "",
                row.get("pharmaceutical_form_raw") or "",
                row.get("product_presentation_dosage_raw") or "",
            )
        )
        selected = []
        seen_presentations: set[tuple[str | None, str | None]] = set()
        for record in current_rows:
            strength = (record.get("product_presentation_dosage_raw") or "").casefold()
            if not re.search(r"mg|\bg\b|ml|%", strength):
                continue
            presentation = (record.get("pharmaceutical_form_raw"), record.get("product_presentation_dosage_raw"))
            if presentation not in seen_presentations:
                selected.append(record)
                seen_presentations.add(presentation)
            if len(selected) >= limit:
                break
        return selected

    def _build_identity_packet(
        self,
        packet: dict[str, Any],
        question: str,
        matched_medicines: list[dict[str, str]],
        wants_nomenclature: bool,
        use_llm: bool,
    ) -> dict[str, Any]:
        citations: list[dict[str, Any]] = []
        lines: list[str] = []
        for match in matched_medicines:
            mid = match["medicine_id"]
            record = self.medicine_by_id[mid]
            cid = f"C{len(citations) + 1}"
            summary = (
                f"DCI normalisée : {record['standardized_dci']} | "
                f"Substances actives : {', '.join(record.get('active_ingredients', []))} | "
                f"Code ATC vérifié : {record.get('atc_code_validated')} | "
                f"Statut nomenclature Algérie : {record.get('availability_status_normalized')} | "
                f"Alias : {', '.join(record.get('search_aliases', []))} | "
                f"Association : {'oui' if record.get('is_combination_medicine') else 'non'}"
            )
            citations.append(
                {
                    "citation_id": cid,
                    "source_ref": mid,
                    "source_document_id": "medicines_cleaned.json",
                    "citation_role": "identity_metadata",
                    "verification_status": record.get("atc_validation_status", "verified"),
                    "evidence_scope": "medicine_identity",
                    "text": summary,
                }
            )
            lines.append(f"[{cid}] {summary}")

        if wants_nomenclature:
            nom_rows = self._nomenclature_rows({item["medicine_id"] for item in matched_medicines})
            for row in nom_rows:
                cid = f"C{len(citations) + 1}"
                row_text = (
                    f"{row.get('commercial_name_raw')} ({row.get('dci_raw')}) — "
                    f"Forme : {row.get('pharmaceutical_form_raw')}, "
                    f"Dosage présentation : {row.get('product_presentation_dosage_raw')}, "
                    f"Enregistrement : {row.get('registration_number_raw')} "
                    f"[{row.get('raw_row_reference')}]"
                )
                citations.append(
                    {
                        "citation_id": cid,
                        "source_ref": f"SRC001:{row.get('nomenclature_record_id')}",
                        "source_document_id": "SRC001_NOMENCLATURE_AOUT_2026",
                        "citation_role": "official_nomenclature",
                        "verification_status": "official_nomenclature_record",
                        "evidence_scope": "product_presentation",
                        "text": row_text,
                    }
                )
                lines.append(f"[{cid}] {row_text}")

        answer = "\n\n".join(lines)
        validation = validate_extract(answer, citations)
        packet["response_route"] = "identity_nomenclature"
        packet["evidence_tier"] = "structured_metadata_and_nomenclature"
        packet["retrieval"]["status"] = "skipped_identity_nomenclature_route"
        packet["citations"] = citations
        packet["numeric_validation"] = validation
        packet["answer_excerpt"] = answer if validation["passed"] else None
        if use_llm and packet.get("answer_excerpt"):
            generated, metadata = generate_answer(
                question,
                citations,
                "Product presentation dosages are not patient posology.",
            )
            draft_validation = validate_generated(generated, citations)
            packet["answer_generation"] = {
                "mode": "groq",
                "generated": True,
                "draft_validation": draft_validation,
                **metadata,
            }
            if draft_validation["passed"]:
                packet["numeric_validation"] = draft_validation
                packet["answer_excerpt"] = generated
            else:
                packet["answer_generation"]["fallback_used"] = True
                packet["numeric_validation"] = validation
        return packet

    def _should_fallback_to_retrieval(
        self,
        question: str,
        outcome: dict[str, Any],
        matched_medicines: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        """Return fallback descriptor only for coverage gaps, never for safety abstentions."""
        if len(matched_medicines) != 1:
            return None
        status = outcome.get("status")
        if status in {"uncertain_medicine", "no_pair_interaction_evidence", "no_class_evidence"}:
            return None

        fallback_intent = detect_fallback_intent(question)
        if status == "no_graph_evidence" and outcome.get("intent") == "adverse_effect":
            return fallback_intent or {"intent": "adverse_effect", "section_prefixes": ("4.8",), "matched_keywords": []}
        if status == "uncertain_intent":
            if fallback_intent is not None:
                return fallback_intent
            # If the user asks about a specific declared clinical context (e.g. age/children,
            # pregnancy, renal/hepatic) for an identified medicine without hitting an explicit
            # graph intent keyword, allow retrieval fallback while keeping vague broad-risk
            # queries ("Quels sont les risques de...") as abstentions.
            matched_contexts = self.reasoner.context_matches(question, self.rules.get("context_rules", []))
            if matched_contexts and not contains_phrase(normalize(question), "risques de"):
                return {
                    "intent": f"context_{matched_contexts[0]['context']}",
                    "section_prefixes": ("4.2", "4.3", "4.4", "4.6"),
                    "matched_keywords": matched_contexts[0].get("matched_keywords", []),
                }
            return None
        if status in {"no_graph_evidence", "no_context_matched_evidence"}:
            intent = outcome.get("intent")
            if intent in {"contraindication", "indication"} and outcome.get("selected_context"):
                return {
                    "intent": f"{intent}_retrieval_fallback",
                    "section_prefixes": ("4.3", "4.4", "4.6") if intent == "contraindication" else ("4.1",),
                    "matched_keywords": [],
                }
            if fallback_intent is not None and intent != "interaction":
                return fallback_intent
        return None

    def answer(self, question: str, top_k: int = 5, use_llm: bool = False) -> dict[str, Any]:
        matched_medicines = self.reasoner.medicine_matches(question, self.medicines)
        normalized_question = normalize(question)

        packet: dict[str, Any] = {
            "schema_version": "1.1",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "response_route": "abstention",
            "evidence_tier": "none",
            "reasoning": None,
            "retrieval": {"method": "BM25 + semantic RRF", "status": "not_run", "results": []},
            "citations": [],
            "answer_excerpt": None,
            "numeric_validation": {"rule_id": "R007", "passed": True, "numeric_spans": [], "blocked_spans": []},
            "source_conflict_review": {
                "rule_id": "R008",
                "status": "not_assessable_missing_claim_annotations",
                "conflicts": [],
                "note": "Add reviewed source claims and authority ranks before resolving conflicts.",
            },
            "answer_generation": {"mode": "extractive", "generated": False},
            "safety_note": "Educational prototype only. Not a diagnosis, prescription, or safety decision.",
        }

        # Tier 0: Explicit out-of-scope prescribing requests without a medicine
        if not matched_medicines and any(contains_phrase(normalized_question, cue) for cue in OUT_OF_SCOPE_ADVICE_CUES):
            packet["reasoning"] = {
                "status": "uncertain_medicine",
                "message": "Question asks for treatment selection or dosing advice without naming a project medicine; abstain.",
                "applied_rule": self.reasoner.applied_rule(self.rules, "R003"),
                "trace": [{"step": 1, "action": "out_of_scope_prescribing_abstention"}],
                "evidence": [],
            }
            packet["answer_excerpt"] = "Abstention: this system does not recommend treatments or doses; no project medicine was identified."
            return packet

        # Tier 2 (Identity / Nomenclature) when no clinical intent is requested
        is_id_nom, wants_nomenclature = is_identity_nomenclature_query(question, self.rules)
        if is_id_nom and matched_medicines:
            packet["reasoning"] = {
                "status": "identity_nomenclature_routed",
                "message": "Question routed to structured medicine identity and official Algerian nomenclature metadata.",
                "medicines": matched_medicines,
                "trace": [{"step": 1, "action": "route_identity_nomenclature", "wants_nomenclature": wants_nomenclature}],
                "evidence": [],
            }
            return self._build_identity_packet(packet, question, matched_medicines, wants_nomenclature, use_llm)

        # Tier 1: Knowledge-graph reasoning first
        outcome = self.reasoner.reason(question, self.rules, self.medicines, self.nodes, self.edges, self.passages)
        packet["reasoning"] = outcome

        if outcome.get("status") == "evidence_found":
            packet["response_route"] = "graph_evidence"
            has_verified = any(
                item.get("relation", {}).get("verification_status") == "manually_verified"
                for item in outcome.get("evidence", [])
            )
            packet["evidence_tier"] = "graph_manually_verified" if has_verified else "graph_extracted_unverified"

            medicine_id = (outcome.get("medicine") or {}).get("medicine_id")
            retrieved = self.hybrid_retrieve(question, medicine_id, top_k) if medicine_id else []
            packet["retrieval"] = {
                "method": "BM25 + semantic RRF",
                "status": "retrieved_supplemental" if retrieved else "no_retrieval_results",
                "results": retrieved,
            }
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
                    citations.append(
                        {
                            "citation_id": f"C{len(citations) + 1}",
                            "passage_id": pid,
                            "source_document_id": source.get("source_document_id"),
                            "source_type": source.get("source_type"),
                            "section": source.get("section"),
                            "page_start": source.get("page_start"),
                            "page_end": source.get("page_end"),
                            "verification_status": rel.get("verification_status"),
                            "evidence_scope": rel.get("evidence_scope"),
                            "citation_role": "graph_evidence",
                            "text": text,
                        }
                    )
            for item in retrieved:
                pid = item.get("parent_passage_id") or item.get("retrieval_chunk_id")
                if pid in seen:
                    continue
                seen.add(pid)
                citations.append(
                    {
                        "citation_id": f"C{len(citations) + 1}",
                        "passage_id": pid,
                        "source_document_id": item.get("source_document_id"),
                        "section": item.get("section"),
                        "page_start": item.get("page_start"),
                        "page_end": item.get("page_end"),
                        "verification_status": item.get("verification_status"),
                        "evidence_scope": "medicine_specific" if item.get("medicine_id") else None,
                        "citation_role": "retrieval_only_context",
                        "text": item.get("text"),
                        "retrieval_only": True,
                    }
                )
            graph_citations = [item for item in citations if not item.get("retrieval_only")]
            answer = cited_graph_extract(outcome.get("evidence", []), graph_citations)
            validation = validate_extract(answer, citations)
            packet["citations"] = citations
            packet["numeric_validation"] = validation
            packet["answer_excerpt"] = answer if validation["passed"] else None
            if not validation["passed"]:
                packet["answer_blocked_reason"] = "R007 blocked unsupported numeric text."

            if self.claims and medicine_id:
                target_facts = {
                    normalize(str(outcome.get("selected_relation", ""))),
                    normalize(str(outcome.get("intent", ""))),
                }
                conflict_result = reconcile_claims(
                    self.claims,
                    medicine_id,
                    {fact for fact in target_facts if fact},
                    self.source_registry,
                )
                packet["source_conflict_review"] = conflict_result
                if conflict_result["conflicts"]:
                    disclosures = []
                    for conflict in conflict_result["conflicts"]:
                        parts = []
                        for statement in conflict["statements"]:
                            pid = statement.get("passage_id")
                            passage = self.passages.get(pid, {})
                            source_text = passage.get("text") or statement.get("source_excerpt", "")
                            cid = f"C{len(citations) + 1}"
                            citations.append(
                                {
                                    "citation_id": cid,
                                    "passage_id": pid,
                                    "source_document_id": statement.get("source_document_id") or passage.get("source_document_id"),
                                    "source_id": statement.get("source_id"),
                                    "source_title": statement.get("source_title"),
                                    "source_url": statement.get("source_url"),
                                    "authority_rank": statement.get("authority_rank"),
                                    "section": passage.get("section"),
                                    "page_start": passage.get("page_start"),
                                    "page_end": passage.get("page_end"),
                                    "text": source_text,
                                }
                            )
                            statement["citation_id"] = cid
                            parts.append(
                                f"[{cid}] {statement.get('value', '')} — {statement.get('source_title')} "
                                f"(authority rank {statement['authority_rank']})"
                            )
                        disclosures.append(f"Sources differ on {conflict['fact_type']}:\n\n" + "\n\n".join(parts))
                    preferred = next(
                        (c.get("preferred_statement") for c in conflict_result["conflicts"] if c.get("preferred_statement")),
                        None,
                    )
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
                generated, metadata = generate_answer(question, graph_citations)
                draft_validation = validate_generated(generated, graph_citations)
                packet["answer_generation"] = {
                    "mode": "groq",
                    "generated": True,
                    "draft_validation": draft_validation,
                    **metadata,
                }
                if draft_validation["passed"]:
                    packet["numeric_validation"] = draft_validation
                    packet["answer_excerpt"] = generated
                else:
                    fallback = cited_graph_extract(outcome.get("evidence", []), graph_citations)
                    fallback_validation = validate_generated(fallback, graph_citations)
                    packet["answer_generation"]["fallback_used"] = fallback_validation["passed"]
                    packet["numeric_validation"] = fallback_validation
                    packet["answer_excerpt"] = fallback if fallback_validation["passed"] else None
                    if not fallback_validation["passed"]:
                        packet["answer_blocked_reason"] = "Generated text failed citation/R007 validation and no cited extractive fallback passed."
            return packet

        # Tier 3: Hybrid retrieval fallback only for recognized single-medicine coverage gaps
        fallback_descriptor = self._should_fallback_to_retrieval(question, outcome, matched_medicines)
        if fallback_descriptor is not None:
            medicine_id = matched_medicines[0]["medicine_id"]
            retrieved = self.hybrid_retrieve(
                question,
                medicine_id,
                top_k,
                preferred_section_prefixes=fallback_descriptor.get("section_prefixes", ()),
            )
            if retrieved:
                packet["response_route"] = "hybrid_retrieval_fallback"
                packet["evidence_tier"] = "retrieval_only_unverified_passage"
                packet["fallback_intent"] = fallback_descriptor["intent"]
                packet["retrieval"] = {
                    "method": "BM25 + semantic RRF (section-aware, Title-filtered)",
                    "status": "retrieved_fallback_primary",
                    "results": retrieved,
                }
                citations = []
                for item in retrieved:
                    parent_id = item.get("parent_passage_id") or item.get("retrieval_chunk_id")
                    parent_passage = self.passages.get(parent_id, {})
                    citations.append(
                        {
                            "citation_id": f"C{len(citations) + 1}",
                            "passage_id": parent_id,
                            "retrieval_chunk_id": item.get("retrieval_chunk_id"),
                            "source_document_id": parent_passage.get("source_document_id") or item.get("source_document_id"),
                            "section": item.get("section"),
                            "page_start": item.get("page_start"),
                            "page_end": item.get("page_end"),
                            "verification_status": "retrieval_only_unverified_passage",
                            "evidence_scope": "medicine_specific",
                            "citation_role": "retrieval_fallback_evidence",
                            "text": item.get("text"),
                            "retrieval_only": True,
                        }
                    )
                answer = cited_retrieval_extract(citations, limit=min(3, len(citations)))
                validation = validate_extract(answer, citations)
                packet["citations"] = citations
                packet["numeric_validation"] = validation
                packet["answer_excerpt"] = answer if validation["passed"] else None
                if not validation["passed"]:
                    packet["answer_blocked_reason"] = "R007 blocked unsupported numeric text in retrieval fallback."

                if self.claims:
                    conflict_result = reconcile_claims(
                        self.claims,
                        medicine_id,
                        {normalize(fallback_descriptor["intent"])},
                        self.source_registry,
                    )
                    packet["source_conflict_review"] = conflict_result

                if use_llm and packet.get("answer_excerpt"):
                    generated, metadata = generate_answer(
                        question,
                        citations,
                        "These passages come from hybrid document retrieval because no structured graph relation covers this question yet.",
                    )
                    draft_validation = validate_generated(generated, citations)
                    packet["answer_generation"] = {
                        "mode": "groq",
                        "generated": True,
                        "draft_validation": draft_validation,
                        **metadata,
                    }
                    if draft_validation["passed"]:
                        packet["numeric_validation"] = draft_validation
                        packet["answer_excerpt"] = generated
                    else:
                        fallback = cited_retrieval_extract(citations, limit=min(3, len(citations)))
                        fallback_validation = validate_extract(fallback, citations)
                        packet["answer_generation"]["fallback_used"] = fallback_validation["passed"]
                        packet["numeric_validation"] = fallback_validation
                        packet["answer_excerpt"] = fallback if fallback_validation["passed"] else None
                return packet

        # Tier 4: Mandatory safe abstention
        packet["response_route"] = "abstention"
        packet["evidence_tier"] = "none"
        packet["retrieval"]["status"] = "skipped_safety_abstention"
        packet["answer_excerpt"] = outcome.get("message") or "Insufficient matching source-backed graph evidence; abstain."
        return packet


def get_engine() -> UnifiedEvidenceEngine:
    global _ENGINE_CACHE
    if _ENGINE_CACHE is None:
        _ENGINE_CACHE = UnifiedEvidenceEngine()
    return _ENGINE_CACHE


def run(question: str, top_k: int = 5, use_llm: bool = False) -> dict[str, Any]:
    return get_engine().answer(question, top_k=top_k, use_llm=use_llm)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", required=True, help="Question to route through the unified evidence pipeline.")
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
