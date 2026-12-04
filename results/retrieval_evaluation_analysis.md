# Analyse de l'évaluation du retrieval (BM25 vs recherche sémantique)

Jeu de 15 questions (Q01–Q15), top-k = 3, métriques Hit@3 et MRR@3.
Source des résultats : `results/retrieval_evaluation.json` et `results/retrieval_evaluation.csv`.
Ground truth : `evaluation_questions.json` (scoring par identifiant exact de chunk).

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
| Q06 | 1 / 1 / 1.00 | 0 / – / 0 | **Autre RCP et autre section.** Le top-1 vient du RCP EG Labo et le chunk Panpharma remonte en 4.6 au lieu de 4.3. L'information est peut-être équivalente, à vérifier avant de parler d'échec réel. |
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

- Le chunk titre « 1. DENOMINATION DU MEDICAMENT », très court et réduit au nom du produit, arrive en tête en BM25 pour Q03, Q10 et Q13, soit 3 des 4 échecs de BM25 (Q02, Q03, Q10, Q13).
- Pour la sémantique, Q05 et Q06 sont des confusions de produit entre RCP d'une même DCI (M006 compte plusieurs RCP).
- Les deux méthodes divergent sur Q05 et Q06 (BM25 gagne) et sur Q13 (sémantique gagne) : elles sont plutôt complémentaires.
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

- Scoring par identifiant exact : il sous-estime la qualité du retrieval quand plusieurs chunks contiennent la même information (corrigé pour Q14 ; Q06 reste à examiner).
- Les causes des échecs sont établies à partir du texte des chunks attendus (`retrieval_chunks.jsonl`) et des top-3 retournés. Elles n'ont pas été testées par ablation.
- On ne sait pas si BM25 indexe `text` ou `embedding_text` (ce dernier commence par la DCI) : à vérifier dans le code.
- **L'avant/après de la correction sur les 3 questions rénales demandé par l'enseignant n'est pas dans ce fichier** : aucune trace dans les fichiers de résultats actuels. À ajouter uniquement avec des résultats réels.

## 7. Reproductibilité

```bash
python scripts/evaluate_retrieval.py --questions evaluation_questions.json --top-k 3
```

Sorties : `results/retrieval_evaluation.json` et `results/retrieval_evaluation.csv`.
