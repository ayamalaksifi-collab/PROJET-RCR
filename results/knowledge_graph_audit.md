# Audit du graphe de connaissances

## Résumé

| Indicateur | Valeur |
|---|---:|
| Médecines | 40 |
| Documents sources | 108 |
| Passages | 6414 |
| Noeuds totaux | 9072 |
| Relations totales | 9348 |
| Relations cliniques candidates | 730 |
| Contre-indications : noeuds | 98 |
| Contre-indications : relations | 123 |
| Indications : noeuds | 51 |
| Indications : relations | 54 |
| Interactions : termes | 452 |
| Interactions : relations | 553 |
| Cas en file de revue | 162 |
| Extrémités d'arêtes manquantes | 0 |
| Échantillon à vérifier manuellement | 30 relations |
| Relations vérifiées par une personne | 0/30 |
| Relations restant à vérifier | 30/30 |
| Taux de justesse | Non calculable avant revue humaine |
| Graine reproductible | `20261204` |

L'échantillon ci-dessous a été tiré avant l'ajout des candidats d'indications et d'interactions; il ne représente donc que des contre-indications. Aucune des 30 citations n'a encore été validée par une personne. La comparaison automatique de texte ne constitue pas une preuve de soutien sémantique.

## Relations par type

| Type de relation | Nombre |
|---|---:|
| `contains_passage` | 6414 |
| `has_brand` | 619 |
| `has_contraindication` | 123 |
| `has_dci` | 40 |
| `has_form` | 255 |
| `has_indication` | 54 |
| `has_registration` | 1015 |
| `has_source_document` | 108 |
| `has_strength` | 167 |
| `interacts_with` | 553 |

## Cas en file de revue par type

| Type de relation | Nombre |
|---|---:|
| `has_contraindication` | 37 |
| `has_indication` | 17 |
| `interacts_with` | 108 |

## Échantillon de 30 relations à vérifier manuellement

Échantillonnage déterministe avec la graine 20261204.
Résultat à compléter : `results/knowledge_graph_manual_audit.csv`.

| # | Relation | Médecine | Vérification humaine | Relation proposée |
|---:|---|---|---|---|
| 1 | `has_contraindication` | `med:M009` | À vérifier | Hypersensibilité connue aux sulfamides |
| 2 | `has_contraindication` | `med:M007` | À vérifier | Hypersensibilité à la substance active ou à l'un des excipients mentionnés à la rubrique 6.1 |
| 3 | `has_contraindication` | `med:M001` | À vérifier | insuffisance hépatique sévère |
| 4 | `has_contraindication` | `med:M006` | À vérifier | Enfant de moins de 6 ans : risque de fausse route : utiliser une autre présentation |
| 5 | `has_contraindication` | `med:M002` | À vérifier | lupus érythémateux disséminé |
| 6 | `has_contraindication` | `med:M003` | À vérifier | insuffisance rénale sévère (voir rubrique 4.4) |
| 7 | `has_contraindication` | `med:M010` | À vérifier | chez les patients qui sont traités simultanément ou qui ont été traités dans les 14 jours précédents par les inhibiteurs de la monoamine oxydase (MAO) (voir rubrique 4.5) |
| 8 | `has_contraindication` | `med:M003` | À vérifier | Hypersensibilité à la substance active ou à l'un des excipients mentionnés à la rubrique 6.1 |
| 9 | `has_contraindication` | `med:M002` | À vérifier | ulcère peptique évolutif, antécédents d'ulcère peptique, hémorragie digestive ou antécédents d'hémorragie digestive récurrente (2 épisodes distincts, ou plus, d'hémorragie ou d'ulcération objectivés) |
| 10 | `has_contraindication` | `med:M007` | À vérifier | ulcère peptique évolutif ou récent, antécédents d'ulcère peptique ou d'hémorragie récurrente (2 épisodes distincts ou plus d'hémorragie ou d'ulcération objectivés) |
| 11 | `has_contraindication` | `med:M011` | À vérifier | Chez tous les patients de moins de 18 ans après amygdalectomie et/ou adénoïdectomie dans le cadre d’un syndrome d’apnée obstructive du sommeil, en raison de l’augmentation du risque d’évènement indésirable grave pouvant mettre en jeu le pronostic vital (voir rubrique 4.4) |
| 12 | `has_contraindication` | `med:M008` | À vérifier | antécédents de réaction cutanée (quelle qu’en soit la sévérité) au piroxicam, à d’autres AINS et autres médicaments |
| 13 | `has_contraindication` | `med:M012` | À vérifier | Risques de rétention urinaire liés à des troubles urétroprostatiques |
| 14 | `has_contraindication` | `med:M006` | À vérifier | Grossesse, à partir du début du 6ème mois (au-delà de 24 semaines d’aménorrhée) (voir rubrique 4.6) |
| 15 | `has_contraindication` | `med:M012` | À vérifier | Hypersensibilité à la substance active ou à l'un des excipients mentionnés à la rubrique 6.1 |
| 16 | `has_contraindication` | `med:M008` | À vérifier | antécédents d'ulcère, d'hémorragie ou de perforation gastro-intestinale |
| 17 | `has_contraindication` | `med:M008` | À vérifier | insuffisance rénale sévère |
| 18 | `has_contraindication` | `med:M006` | À vérifier | en association avec le méthotrexate utilisé à des doses supérieures à 20 mg/semaine (voir rubrique 4.5) et pour des doses anti-inflammatoires (≥ 1 g par prise et/ou ≥ 3 g par jour) ou pour des doses antalgiques ou antipyrétiques (≥ 500 mg par prise et/ou < 3 g par jour) d’acide acétylsalicylique |
| 19 | `has_contraindication` | `med:M002` | À vérifier | antécédents d'asthme déclenchés par la prise d'ibuprofène ou de substances d'activité proche telles que : autres AINS, acide acétylsalicylique |
| 20 | `has_contraindication` | `med:M011` | À vérifier | Hypersensibilité à l’un des excipients mentionnés à la rubrique 6.1. Liées au paracétamol |
| 21 | `has_contraindication` | `med:M008` | À vérifier | insuffisance hépato ‑ cellulaire sévère |
| 22 | `has_contraindication` | `med:M002` | À vérifier | insuffisance rénale sévère |
| 23 | `has_contraindication` | `med:M008` | À vérifier | en association au mifamurtide (voir rubrique 4.5) |
| 24 | `has_contraindication` | `med:M011` | À vérifier | Au cours de l'allaitement (voir rubrique 4.6) |
| 25 | `has_contraindication` | `med:M003` | À vérifier | hypersensibilité au diclofénac ou à l’un des excipients mentionnés à la rubrique 6.1 |
| 26 | `has_contraindication` | `med:M009` | À vérifier | Allaitement (voir rubriques 4.6 et 5.3) |
| 27 | `has_contraindication` | `med:M006` | À vérifier | Hypersensibilité à l'acide acétylsalicylique ou autres salicylés ou à l'un des excipients mentionnés à la rubrique 6.1 |
| 28 | `has_contraindication` | `med:M010` | À vérifier | en cas d’épilepsie non contrôlée par un traitement |
| 29 | `has_contraindication` | `med:M027` | À vérifier | Une hypotension sévère |
| 30 | `has_contraindication` | `med:M007` | À vérifier | enfants et adolescents de moins de 16 ans |
