# Chiffres de l'extraction clinique

Genere le 2026-12-10T13:00:30+00:00

| Type | Relations | Medicaments avec >=1 relation | Cas en file | Medicaments en file | Sans rien |
|---|---:|---:|---:|---:|---:|
| `has_contraindication` | 123 | 12/40 | 37 | 24 | 6 |
| `has_indication` | 54 | 17/40 | 17 | 11 | 21 |
| `interacts_with` | 553 | 26/40 | 108 | 23 | 10 |

- Relations cliniques : **730** (statuts : {'extracted_not_manually_verified': 730})
- File de revue : **162** cas, dont 132 textes distincts
- Graphe : 9072 noeuds, 9348 aretes

## Motifs en file

- `no_clear_bullet_structure` : 34
- `ends_with_unresolved_cross_reference` : 1
- `likely_dosage_table_or_fragment` : 2
- `indication_candidate_ends_mid_phrase` : 10
- `no_clear_indication_phrase` : 3
- `indication_population_statement_without_specific_use` : 4
- `interaction_text_without_clear_partner_heading` : 108

## Cloture

- `closed_not_a_relation` : 1
- `closed_split_pending_validation` : 29
- `closed_duplicate` : 30
- `closed_not_promoted` : 102
- Encore ouverts : **0**
