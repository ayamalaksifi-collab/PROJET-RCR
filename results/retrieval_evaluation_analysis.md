# Analyse de l'évaluation du retrieval (BM25 vs recherche sémantique)

Jeu de 15 questions (Q01–Q15), top-k = 3, métriques Hit@3 et MRR@3. Une extension à 18 questions (Q16–Q18, questions rénales) est présentée séparément en section 8.
Source des résultats (Q01–Q15) : `results/retrieval_evaluation_q01-q15.json` et `results/retrieval_evaluation_q01-q15.csv`. Les fichiers `results/retrieval_evaluation.json` et `.csv` correspondent au run étendu à 18 questions (section 8).
Ground truth : `evaluation_questions_q01-q15.json` (15 questions) et `evaluation_questions.json` (18 questions), scoring par identifiant exact de chunk.
## 1. Résultats agrégés

| Métrique | BM25 | Sémantique |
|---|---|---|
| Hit@3 | 73,33 % (11/15) | 66,67 % (10/15) |
| MRR@3 | 0,6889 | 0,6000 |

Avant correction du ground truth de Q14 (premier run) : BM25 Hit@3 = 66,67 % (10/15), MRR@3 = 0,6222 ; sémantique Hit@3 = 60,00 % (9/15), MRR@3 = 0,5333.

Les deux runs utilisent exactement les mêmes questions et les mêmes systèmes ; seul le ground truth de Q14 diffère (voir section 4). Dans les deux cas, l'écart entre BM25 et sémantique est d'une seule question : il ne permet pas de conclure à la supériorité d'une méthode.

## 2. Résultats par question

| Q | BM25 : Hit / rang / RR | Sémantique : Hit / rang / RR | Cause (échec) ou remarque |
|---|---|---|---|
| Q01 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès. |
| Q02 | 0 / – / 0 | 0 / – / 0 | **Écart de vocabulaire.** Le chunk attendu (6.4) dit « A conserver à une température ne dépassant pas 30°C » ; la question dit « entreposer » et « jusqu'à quelle température ». Chunk très court, noyé parmi les chunks de posologie de l'ibuprofène. |
| Q03 | 0 / – / 0 | 0 / – / 0 | **Aucun terme commun.** Le chunk attendu (4.3) dit « enfant de moins de 15 ans » ; la question dit « adolescent de 14 ans ». Il faut déduire 14 < 15, ce que ni BM25 ni le modèle d'embeddings ne fait. Le chunk mélange plusieurs contre-indications (hépatique, rénale, cardiaque, grossesse), ce qui dilue le signal sur l'âge. |
| Q04 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès. |
| Q05 | 1 / 1 / 1.00 | 0 / – / 0 | **Mauvais produit.** Le top-1 sémantique vient d'un autre RCP d'aspirine (EG Labo) et le top-2 est un passage de 4.4 sur l'enfant, pas le « RÉSERVÉ À L'ADULTE » de 4.2. Le modèle ne distingue pas la forme injectable. |
| Q06 | 1 / 1 / 1.00 | 0 / – / 0 | **Mauvais produit et mauvais passage.** Top-1 et top-2 viennent du RCP EG Labo (aspirine orale 500 mg) ; le top-3 est un chunk Panpharma de 4.6 sur les doses ≤ 100 mg/jour, qui ne mentionne pas le stade de contre-indication. Le chunk attendu (4.3, Panpharma) n'apparaît pas. Échec réel, vérifié sur les PDF. |
| Q07 | 1 / 1 / 1.00 | 1 / 2 / 0.50 | Succès (sémantique : bon chunk au rang 2). |
| Q08 | 1 / 1 / 1.00 | 1 / 2 / 0.50 | Succès (sémantique : bon chunk au rang 2). |
| Q09 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès. |
| Q10 | 0 / – / 0 | 0 / – / 0 | **Terme absent du texte.** Le chunk attendu (4.3) dit « Convulsions ou antécédents de troubles convulsifs » ; la question dit « épileptique ». BM25 renvoie le chunk titre (« NEFOPAM ARROW… solution injectable »), la sémantique un passage 4.4 sur les effets anticholinergiques. Le chunk regroupe aussi plusieurs contre-indications sans lien. |
| Q11 | 1 / 3 / 0.33 | 1 / 1 / 1.00 | Succès (BM25 : bon chunk au rang 3). |
| Q12 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès. |
| Q13 | 0 / – / 0 | 1 / 1 / 1.00 | **Chunk titre (BM25).** Le top-1 BM25 est le chunk « 1. DENOMINATION… DICLOFENAC DELBERT 75 mg/3 ml, solution injectable », qui recoupe les mots de la question ; le chunk sur la durée n'apparaît pas dans le top-3. La sémantique le place au rang 1. |
| Q14 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès après correction du ground truth (avant : 0 / – / 0 pour les deux, faux négatif d'identifiant, voir section 4). |
| Q15 | 1 / 1 / 1.00 | 1 / 1 / 1.00 | Succès. |

Les totaux de ce tableau retombent sur les valeurs du dernier run : BM25 10,333/15 = 0,6889 ; sémantique 9/15 = 0,6000.

## 3. Observations

- Le chunk titre « 1. DENOMINATION DU MEDICAMENT », très court et réduit au nom du produit, arrive en tête en BM25 pour Q03, Q10 et Q13, soit 3 des 4 échecs de BM25 (Q02, Q03, Q10, Q13). Explication probable : BM25 favorise les textes courts dont les termes recoupent la question ; non testé par ablation.
- Pour la sémantique, Q05 est une confusion de produit ; Q06 mélange confusion de produit (RCP EG Labo en tête) et mauvais passage (chunk Panpharma 4.6 sur les faibles doses).
- Les deux méthodes divergent sur Q05 et Q06 (BM25 gagne) et sur Q13 (sémantique gagne) : sur ce jeu, elles semblent plutôt complémentaires, mais trois questions ne suffisent pas pour l'affirmer.
- Q02, Q03 et Q10 échouent pour les deux méthodes (sémantique : 5 échecs au total, avec Q05 et Q06) à cause d'un écart entre la formulation de la question et celle du RCP (« entreposer » / « conserver », « 14 ans » / « moins de 15 ans », « épileptique » / « troubles convulsifs »).
- Pas de troncature : la limite de chunk est de 110 tokens pour une limite de 128 du modèle MiniLM (`retrieval_chunks_metadata.json`). Les échecs ne s'expliquent pas par un découpage trop long.

## 4. Q14 : correction du ground truth et rerun

Pour Q14 (« À partir de quel stade de la grossesse DICLOFENAC ARROW 50 mg est-il contre-indiqué ? »), le ground truth initial ne contenait que `RET-RCP-M003-DICLOFENAC_ARROW_50_MG_COMPRIME_GAST-12737ae3c9-008-01-06` (section 4.3). Son texte est très court (« grossesse, à partir du début du 6ème mois (24 semaines d'aménorrhée) ») et ne contient pas le nom du médicament.

Les deux méthodes renvoyaient, dans le même RCP Arrow, deux autres chunks contenant la même information. Ils ont été **relus dans le PDF du RCP** (DICLOFENAC ARROW 50 mg, comprimé gastro-résistant) avant d'être ajoutés au ground truth :

- `…-009-02-02` (section 4.4, p. 4) : le médicament est contre-indiqué chez la femme enceinte à partir du début du 6ème mois de grossesse (24 semaines d'aménorrhée).
- `…-011-01-01` (section 4.6, p. 13) : à partir du début du 6ème mois de grossesse, toute prise, même ponctuelle, est contre-indiquée.

Ces identifiants appartiennent à des passages parents différents de celui du ground truth initial (`…-008-01`), donc un appariement au niveau parent n'aurait pas corrigé ce cas.

**Résultat du rerun** (`evaluate_retrieval.py --top-k 3`, `evaluation_questions.json` corrigé) : Q14 passe à Hit@3 = 1 et RR = 1,0 pour BM25 et pour la sémantique. Les autres questions sont inchangées. Les agrégats sont ceux de la section 1.

**Précaution méthodologique :** la correction a été décidée après avoir observé les résultats bruts. Elle est justifiée par le texte des RCP, mais elle montre qu'un ground truth à un seul chunk est fragile quand plusieurs chunks portent la même information. Les résultats « avant » sont conservés dans la section 1 pour transparence.

## 5. Conclusion

Sur ce jeu de 15 questions, BM25 (11/15, MRR@3 = 0,689) et la recherche sémantique (10/15, MRR@3 = 0,600) sont équivalentes : l'écart est d'une seule question, avant comme après correction de Q14. Seuls les cas qualitatifs sont nets : Q13 en faveur de la sémantique, Q05 et Q06 en faveur de BM25. Trois questions (Q02, Q03, Q10) échouent pour les deux méthodes à cause d'un écart de formulation entre la question et le RCP. Ces résultats décrivent ce jeu de questions et ne se généralisent pas à toute la base.

## 6. Limites et points ouverts

- Scoring par identifiant exact : il sous-estime la qualité du retrieval quand plusieurs chunks contiennent la même information (corrigé pour Q14). Q06 a été examiné sur les PDF : les chunks remontés ne contiennent pas l'information demandée (stade de contre-indication pour des doses > 100 mg/jour, présente en 4.3 du RCP Panpharma). Échec réel, pas un faux négatif d'identifiant ; le ground truth n'est pas modifié.
- Les causes des échecs sont établies à partir du texte des chunks attendus (`retrieval_chunks.jsonl`) et des top-3 retournés. Elles n'ont pas été testées par ablation.
- BM25 et la recherche sémantique indexent le même champ, `embedding_text` (DCI + section + texte du passage), d'après `build_bm25_index.py` et `build_semantic_index.py`. La différence entre les deux méthodes ne vient donc pas du texte indexé.
- Les deux méthodes reçoivent le même filtre : `medicine_id` de la question (`evaluate_retrieval.py`, lignes 115-122), appliqué avant le classement dans `build_bm25_index.py` et `build_semantic_index.py`. Ce filtre porte sur la DCI (ex. M006) et non sur le RCP : plusieurs RCP d'une même DCI restent en concurrence, ce qui explique les confusions de produit de Q05 et Q06.
- Aucune mesure avant/après n'est conservée pour les « 3 questions rénales » : le jeu Q01–Q15 n'en contient pas, et l'audit du graphe (`results/knowledge_graph_manual_audit.csv`, un seul commit `baf114a`) ne contient que trois arêtes « insuffisance rénale sévère » (M002, M003, M008) sans verdict manuel. Pour y répondre, trois questions rénales ont été ajoutées (Q16–Q18, section 8) : il s'agit d'une première mesure, pas d'un avant/après.

## 7. Reproductibilité

```bash
python scripts/evaluate_retrieval.py --questions evaluation_questions_q01-q15.json --top-k 3   # 15 questions
python scripts/evaluate_retrieval.py --questions evaluation_questions.json --top-k 3            # 18 questions
```

Chaque run écrase `results/retrieval_evaluation.json` et `.csv`. Les sorties du run à 15 questions sont conservées dans `results/retrieval_evaluation_q01-q15.json` et `.csv`.

## 8. Extension du jeu : Q16–Q18 (questions rénales)

Trois questions sur l'insuffisance rénale sévère ont été ajoutées (M002, M003, M008). **Précautions :** elles ont été écrites après lecture des chunks attendus (risque de biais), et il s'agit d'une première mesure, pas d'un avant/après. Les chiffres officiels restent ceux des 15 premières questions (section 1).

| Q | BM25 : Hit / rang / RR | Sémantique : Hit / rang / RR | Cause (d'après les top-3) |
|---|---|---|---|
| Q16 | 0 / – / 0 | 0 / – / 0 | Le chunk attendu (4.3) mêle plusieurs contre-indications et « insuffisance rénale sévère » n'en occupe que la fin. BM25 renvoie des chunks 5.1 et 4.6 puis le chunk titre ; la sémantique renvoie des chunks 4.4 sur la surveillance des fonctions rénales. |
| Q17 | 0 / – / 0 | 0 / – / 0 | **Écart de vocabulaire** : « reins fonctionnent très mal » vs « insuffisance rénale sévère ». BM25 renvoie le chunk titre en rang 2 ; la sémantique renvoie en rang 3 un chunk de 4.2 d'un autre RCP diclofénac (Delbert 75 mg) sur l'insuffisance rénale. |
| Q18 | 1 / 2 / 0.50 | 0 / – / 0 | La sémantique renvoie des chunks 5.2 et 4.5 qui recoupent « piroxicam 20 mg ». Le top-1 BM25 est un chunk 4.3 d'un autre RCP piroxicam (solution injectable, `…bcc9245cfc…`) contenant aussi « insuffisance rénale sévère » : la question ne précise pas la forme, donc le ground truth n'a pas été modifié ; avec cet identifiant accepté, le RR de BM25 serait 1,0. |

Agrégats sur 18 questions : BM25 Hit@3 = 66,67 % (12/18), MRR@3 = 0,6019 ; sémantique Hit@3 = 55,56 % (10/18), MRR@3 = 0,5000. L'écart passe à deux questions, ce qui reste trop faible pour conclure. Les causes ci-dessus viennent de la lecture des top-3 et n'ont pas été testées par ablation.