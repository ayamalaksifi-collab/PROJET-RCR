# Clinical relation structure

The knowledge graph uses **one shared node file** and **one shared edge file**.
It does not create one file per medicine or one file per clinical relation.

```text
nodes.jsonl
  ├─ Contraindication nodes       (currently populated from RCP section 4.3)
  ├─ Indication nodes             (reserved for RCP section 4.1 extraction)
  └─ InteractionTerm nodes        (reserved for RCP section 4.5 extraction)

edges.jsonl
  ├─ Medicine → has_contraindication → Contraindication
  ├─ Medicine → has_indication → Indication
  └─ Medicine → interacts_with → InteractionTerm
```

Only real, source-backed facts are inserted. Therefore, the graph currently
contains contraindication records but does not contain placeholder indication
or interaction records. Those will be added after their RCP passages have been
extracted, linked to their source document/page, and marked with their
verification status.

## Current state

- `Contraindication` nodes: 98
- `has_contraindication` edges: 123
- `Indication` nodes/edges: not yet populated
- `InteractionTerm` nodes/edges: not yet populated
