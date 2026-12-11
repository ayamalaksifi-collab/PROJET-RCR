# Clinical relation structure

The knowledge graph stores entities in `nodes.jsonl` and relations in `edges.jsonl`. Clinical relations retain passage, document, section, page, and verification metadata.

## Current graph state

The latest counts are recorded in `graph_metadata.json`. The clinical layer contains source-linked candidate relations for contraindications, indications, and interactions. Automatically extracted relations remain `extracted_not_manually_verified`; they are traceable candidates and must not be described as manually validated clinical facts.

The graph also contains therapeutic-class mappings for all 40 project medicines. Classification edges are navigation metadata, not clinical claims. The manually reviewed AINS example contains five class-level interaction edges grounded in the September 2023 ANSM Thesaurus, page 24. They must be described as class-level evidence, never as an individual medicine's RCP statement.

## Evidence scope and verification status

Scope and verification status are separate fields and must not be used interchangeably:

- `evidence_scope: medicine_specific`: the statement is about the identified project medicine, normally from its RCP/leaflet.
- `evidence_scope: class_level`: the statement applies to a therapeutic class and must not be presented as medicine-specific evidence.
- `verification_status: extracted_not_manually_verified`: an automatically extracted, source-traceable candidate that has not been manually checked.
- `verification_status: manually_verified`: the specific graph relation was checked against its cited source.

Reasoning output includes counts by scope and verification status. Retrieval-only passages are labeled `citation_role: retrieval_only_context`; they can support context but do not create graph relations or upgrade verification status.

Do not change a candidate's verification status based only on plausibility. Keep the five AINS/ANSM edges narrow and manually reviewed; do not bulk-promote ANSM candidates.

Manual clinical edge reviews are recorded in `manual_clinical_reviews.jsonl`. Apply them with `py scripts/apply_manual_clinical_reviews.py`. The script checks the edge identity, linked passage and page, expected source wording, and local PDF SHA-256 before changing the reviewed edge to `manually_verified`. Reapply this script after rebuilding the graph. The current review log covers only the M002 ibuprofen pregnancy contraindication in the IBUPROFENE ALMUS RCP, section 4.3, page 3.

## Answer packet

Run the integrated evidence flow from the repository root:

```powershell
py scripts/run_evidence_answer.py --question "L'ibuprofène est-il contre-indiqué pendant la grossesse ?" --output data/reasoning/answer_packet.json
```

The flow runs graph reasoning first. If that route abstains, it does not use retrieval results to invent a graph fact. When graph evidence is found, it adds medicine-filtered BM25 and semantic retrieval results when the local indexes/model are available, and returns citations and the reasoning trace. Retrieval-only passages are supplemental and do not independently establish a clinical answer. The `answer_excerpt` is a source extract, not patient-facing medical advice.

Optional `--generate` sends only graph-selected evidence to the existing Groq-compatible endpoint (configured with `GROQ_API_KEY` in `.env`; optional model override `GROQ_MODEL`). It requires citations on every generated sentence. If the model omits a citation or fails R007, the model draft is blocked and the packet falls back to the directly cited graph label, if that passes the same citation and number checks. This citation/number gate does not prove that every non-numeric paraphrase is entailed by the source; treat generation as an educational prototype and review output before use.

R007 checks each number against the passage cited beside that displayed excerpt; a failed check blocks the extract. R008 compares only explicit source claim annotations, displays differing claims with citations, and selects a preferred claim only when every comparable claim has a reviewed authority rank. If annotations or ranks are absent, conflict resolution is reported as not assessable rather than assuming sources agree or choosing an authority.

## R008 claim annotation format and current review

When at least two distinct sources have been manually checked for the same medicine and same specific claim, annotate each statement in `data/reasoning/source_claims.jsonl` with a shared `claim_key`, its source registry ID, matching authority rank, source URL, excerpt, and a canonical `value_key`:

```json
{"medicine_id":"M002","fact_type":"contraindication","claim_key":"pregnancy_contraindication","value_key":"canonical_value","value":"reviewed claim value","source_id":"SRC_BDPM","source_title":"Official source title","source_url":"https://example.org/source","source_excerpt":"Exact supporting source text","authority_rank":3,"review_status":"manually_reviewed"}
```

Use the same normalized `medicine_id`, `fact_type`, and `claim_key` only for claims that make the same specific assertion. The runner verifies that the authority rank matches `data/sources/source_registry.json`, requires two distinct sources for each claim key, and reports `reviewed_no_conflict` only for the annotated comparison scope. Differing values are disclosed with both citations; a preferred statement is selected only when one source has a uniquely higher rank. Equal top ranks produce no preferred source. Do not create annotations automatically from similar passages.

The current scoped comparison is M002 ibuprofen pregnancy contraindication. The BDPM IBUPROFENE ALMUS 400 mg record and the AFSSAPS/ANSM ibuprofen advice leaflet both say the contraindication begins at the start of month six. Their authority ranks are both 3, so this comparison finds no disagreement and does not establish a global absence of conflicts. The ANSM document is an older public leaflet and is supplemental to the product RCP.
