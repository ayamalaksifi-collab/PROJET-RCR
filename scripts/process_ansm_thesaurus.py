"""Extract and process targeted, page-traceable ANSM interaction evidence.

This is deliberately a source-processing step, not an automatic clinical-fact
generator. It retains pages relevant to the 40 medicines/classes and marks
them for relation-specific review before they become graph edges.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import fitz


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "Pharmeazor" / "documents" / "ansm-file" / "ansm_thesaurus_interactions_september_2023.pdf"
OUT = ROOT / "data" / "processed"
FULL_TEXT = OUT / "ansm_thesaurus_interactions_september_2023.txt"
PASSAGES = OUT / "ansm_thesaurus_relevant_interactions.jsonl"
REPORT = OUT / "ansm_thesaurus_processing_report.json"

SOURCE_ID = "ANSM_THESAURUS_INTERACTIONS_SEPTEMBER_2023"
SOURCE_VERSION = "September 2023"

# These are graph-facing classes/medicines. A match only identifies a page for
# review; it does not assert that every interaction on that page applies to it.
TARGETS = {
    "ains": ["anti-inflammatoires non stéroïdiens", "ains"],
    "acide_acetylsalicylique": ["acide acetylsalicylique"],
    "paracetamol": ["paracetamol"],
    "tramadol": ["tramadol"],
    "nefopam": ["nefopam"],
    "penicillines": ["penicillines", "amoxicilline"],
    "cephalosporines": ["cephalosporines", "cefixime", "cefuroxime", "ceftriaxone"],
    "macrolides": ["macrolides", "azithromycine", "clarithromycine"],
    "fluoroquinolones": ["fluoroquinolones", "ciprofloxacine", "levofloxacine"],
    "tetracyclines": ["tetracyclines", "doxycycline"],
    "cotrimoxazole": ["cotrimoxazole"],
    "metronidazole": ["metronidazole"],
    "aminosides": ["aminosides", "gentamicine"],
    "clindamycine": ["clindamycine"],
    "inhibiteurs_calciques": ["antagonistes des canaux calciques", "amlodipine", "nifedipine"],
    "iec": ["inhibiteurs de l'enzyme de conversion", "perindopril", "ramipril", "enalapril"],
    "ara_ii": ["antagonistes des recepteurs de l'angiotensine ii", "losartan", "valsartan"],
    "beta_bloquants": ["beta-bloquants", "bisoprolol", "atenolol", "nebivolol"],
    "diuretiques": ["diuretiques", "hydrochlorothiazide", "indapamide", "spironolactone"],
    "methyldopa": ["methyldopa"],
}


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value.casefold()).strip()


def repair_mojibake(value: str) -> str:
    """Repair the PDF's common UTF-8-as-Latin-1 extraction artefacts safely."""
    if not any(marker in value for marker in ("Ã", "Â", "â€")):
        return value
    try:
        repaired = value.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return value
    return repaired if repaired.count("�") <= value.count("�") else value


def phrase_in(text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(norm(phrase))}(?!\w)", norm(text)))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def main() -> None:
    if not PDF.exists():
        raise FileNotFoundError(PDF)
    OUT.mkdir(parents=True, exist_ok=True)
    document = fitz.open(PDF)
    full_pages: list[str] = []
    candidates: list[dict] = []
    match_counts: Counter[str] = Counter()

    for zero_index, page in enumerate(document):
        pdf_page = zero_index + 1
        text = repair_mojibake(page.get_text("text")).strip()
        full_pages.append(f"\n\n===== PDF PAGE {pdf_page} =====\n{text}\n")
        # Pages 1-5 are cover/introduction/table-of-contents material, not
        # interaction entries. Keep them in full text but exclude from candidates.
        if pdf_page <= 5 or not text:
            continue
        matches = {}
        for target, aliases in TARGETS.items():
            alias_hits = [alias for alias in aliases if phrase_in(text, alias)]
            if alias_hits:
                matches[target] = alias_hits
                match_counts[target] += 1
        if not matches:
            continue
        candidates.append({
            "passage_id": f"ANSM-2023-P{pdf_page:03d}",
            "source_document_id": SOURCE_ID,
            "source_pdf": "Pharmeazor/documents/ansm-file/ansm_thesaurus_interactions_september_2023.pdf",
            "source_type": "interaction_thesaurus",
            "authority": "ANSM (France, institutional source)",
            "source_version": SOURCE_VERSION,
            "page_start": pdf_page,
            "page_end": pdf_page,
            "section": "ANSM interaction-thesaurus page candidate",
            "text": text,
            "matched_graph_targets": matches,
            "selection_method": "targeted_page_match_against_40_medicines_and_atc_derived_classes",
            "verification_status": "extracted_not_manually_verified",
            "relation_policy": "Page retained for relation-specific review; a term elsewhere on this page does not prove every interaction on the page applies to that target.",
        })

    FULL_TEXT.write_text("".join(full_pages), encoding="utf-8")
    write_jsonl(PASSAGES, candidates)
    unmatched = sorted(set(TARGETS) - set(match_counts))
    report = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_document_id": SOURCE_ID,
        "source_pdf": "Pharmeazor/documents/ansm-file/ansm_thesaurus_interactions_september_2023.pdf",
        "source_version": SOURCE_VERSION,
        "pdf_pages": len(document),
        "ocr_used": False,
        "full_text_output": str(FULL_TEXT.relative_to(ROOT)),
        "relevant_page_candidates_output": str(PASSAGES.relative_to(ROOT)),
        "relevant_page_candidates": len(candidates),
        "targets_found_page_count": dict(sorted(match_counts.items())),
        "targets_without_page_match": unmatched,
        "important_limit": "Candidates are page-level ANSM evidence. Before adding a clinical graph edge, manually identify the exact source heading, partner term, interaction level and supporting wording.",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
