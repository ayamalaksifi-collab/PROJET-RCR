# Week 4 — Explicit reasoning over the knowledge graph

## Goal

Route a question through explicit, inspectable rules before any language-model
response is formulated:

```text
Question → medicine identification → intent identification → graph relation
→ evidence passage/page → grounded response or safe no-evidence result
```

## Files

- `data/reasoning/rules.json`: the keyword rules and safety policy.
- `scripts/run_graph_reasoning.py`: applies the rules and records the trace.
- `data/reasoning/reasoning_test_questions.json`: separate Week 4 tests.
- `data/reasoning/reasoning_results.json`: generated traces; created when the
  test batch runs.

## Current rule status

| Intent | Graph relation | Current status |
|---|---|---|
| Contraindication | `has_contraindication` | Active: candidate relations exist in the graph. |
| Indication | `has_indication` | Rule ready; waits for section 4.1 graph relations. |
| Interaction | `interacts_with` | Rule ready; waits for section 4.5 graph relations. |

## Run

```powershell
py scripts\run_graph_reasoning.py --question "L'ibuprofène est-il contre-indiqué pendant la grossesse ?"
py scripts\run_graph_reasoning.py --tests data\reasoning\reasoning_test_questions.json
```

## LLM boundary

The current script performs deterministic routing and evidence retrieval. It
does not call an LLM. Each returned graph relation now includes both its short
structured fact and the full processed source passage plus a focused excerpt.
When an LLM is attached later, it may only reformulate that evidence packet; it
must not add clinical facts, patient-specific advice or dosing recommendations
that are absent from the graph evidence.
