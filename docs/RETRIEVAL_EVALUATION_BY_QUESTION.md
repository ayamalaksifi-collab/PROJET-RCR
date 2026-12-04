# Évaluation de la recherche — tableau par question

## Périmètre et méthode

Cette évaluation porte sur 15 questions dont les passages attendus ont été
identifiés dans les RCP. Chaque méthode recherche uniquement dans les passages
du médicament concerné (`medicine_id`). Le résultat est un **succès strict**
lorsqu'au moins un identifiant de chunk attendu apparaît parmi les trois
premiers résultats.

- **Hit@3** : `1` si un passage attendu est dans les trois premiers résultats,
  sinon `0`.
- **Rang** : position du premier passage attendu ; `—` signifie absent du top 3.
- **MRR@3** : `1/rang` si le passage attendu est retrouvé, sinon `0`.

Cette règle est reproductible, mais elle est stricte : un passage différent
peut répondre correctement à la question sans être compté comme succès. Les
cas de ce type sont signalés ci-dessous et devront être ajoutés aux passages
attendus après vérification humaine, sans modifier les résultats initiaux.

Source machine : `results/retrieval_evaluation.json`.

## Résultats par question

| ID | Médicament / thème | BM25 Hit@3 | Rang BM25 | MRR@3 BM25 | Sémantique Hit@3 | Rang sémantique | MRR@3 sémantique | Analyse de l'échec ou observation |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Q01 | Ibuprofène — posologie dysménorrhées | 1 | 1 | 1,000 | 1 | 1 | 1,000 | Les deux méthodes retrouvent le passage exact. |
| Q02 | Ibuprofène — conservation / température | 0 | — | 0,000 | 0 | — | 0,000 | Échec réel : les termes « ibuprofène 400 mg » et « comprimé » favorisent des passages de posologie ; le passage de conservation n'est pas dans le top 3. |
| Q03 | Naproxène — âge (adolescent de 14 ans) | 0 | — | 0,000 | 0 | — | 0,000 | Échec réel : aucun top 3 ne traite la limite d'âge ; BM25 privilégie le nom/forme, la sémantique privilégie une phrase pharmacocinétique contenant « 500 mg ». |
| Q04 | Naproxène — traitement d'attaque | 1 | 1 | 1,000 | 1 | 1 | 1,000 | Les deux méthodes retrouvent le passage exact. |
| Q05 | Acide acétylsalicylique injectable — adulte/enfant | 1 | 1 | 1,000 | 0 | — | 0,000 | BM25 retrouve le passage exact « réservé à l'adulte ». La sémantique retrouve des passages sur des enfants, mais provenant d'un autre document/produit du même médicament : pertinent en surface, mais échec strict pour le produit injectable attendu. |
| Q06 | Acide acétylsalicylique injectable — grossesse >100 mg/j | 1 | 1 | 1,000 | 0 | — | 0,000 | BM25 retrouve le passage exact de 4.3. La sémantique renvoie des passages grossesse proches mais non étiquetés comme chunks attendus ; vérifier manuellement s'ils concernent le même produit avant d'élargir la référence attendue. |
| Q07 | Tramadol — maximum journalier | 1 | 1 | 1,000 | 1 | 2 | 0,500 | Les deux méthodes réussissent ; BM25 classe le passage attendu plus haut. |
| Q08 | Tramadol — contre-indication / médicaments dans les 14 jours | 1 | 1 | 1,000 | 1 | 2 | 0,500 | Les deux méthodes réussissent ; BM25 classe le passage attendu plus haut. |
| Q09 | Néfopam — dose maximale sur 24 h | 1 | 1 | 1,000 | 1 | 1 | 1,000 | Les deux méthodes retrouvent le passage attendu. |
| Q10 | Néfopam — épilepsie | 0 | — | 0,000 | 0 | — | 0,000 | Échec réel : aucun top 3 ne traite l'épilepsie/contre-indication. La requête contient peu de vocabulaire commun avec le passage attendu. |
| Q11 | Paracétamol — adulte <50 kg | 1 | 3 | 0,333 | 1 | 1 | 1,000 | Les deux méthodes réussissent ; la sémantique classe mieux le passage attendu. |
| Q12 | Paracétamol — grossesse | 1 | 1 | 1,000 | 1 | 1 | 1,000 | Les deux méthodes retrouvent un passage attendu. |
| Q13 | Diclofénac injectable — durée du traitement | 0 | — | 0,000 | 1 | 1 | 1,000 | Échec BM25 : le mot « traitement » est trop général et BM25 privilégie des passages de dénomination/grossesse. La sémantique retrouve le passage exact « 2 à 3 jours ». |
| Q14 | Diclofénac — grossesse / contre-indication | 0 | — | 0,000 | 0 | — | 0,000 | **Faux échec probable de l'étiquette stricte** : les deux méthodes renvoient dans le top 2 des passages qui répondent explicitement « début du 6e mois / 24 SA », mais ces chunks n'étaient pas inclus dans la liste attendue initiale. Validation humaine nécessaire avant d'ajouter ces chunks comme références acceptées. |
| Q15 | Ibuprofène — lupus érythémateux disséminé | 1 | 1 | 1,000 | 1 | 1 | 1,000 | Les deux méthodes retrouvent le passage exact de contre-indications. |

## Synthèse stricte actuelle

| Méthode | Succès stricts | Hit@3 | MRR@3 |
|---|---:|---:|---:|
| BM25 | 10 / 15 | 66,7 % | 0,622 |
| Recherche sémantique MiniLM | 9 / 15 | 60,0 % | 0,533 |

## Interprétation prudente

Sur ce jeu de 15 questions, BM25 obtient un meilleur résultat strict que la
recherche sémantique. Cela ne suffit pas pour conclure qu'il est globalement
meilleur : l'échantillon est petit et Q14 montre qu'un système peut fournir une
réponse correctement étayée tout en étant compté en échec si le jeu de
références attendues est incomplet.

Les échecs à traiter en priorité sont Q02, Q03 et Q10, où les trois premiers
résultats ne répondent pas à la question. Q05, Q06 et Q14 nécessitent une
vérification humaine des passages retournés avant toute correction des labels.

## Travail restant pour la preuve demandée par l'enseignant

1. Vérifier les passages alternatifs de Q05, Q06 et Q14 dans les PDF et mettre
   à jour le jeu de références si ces passages soutiennent réellement la même
   réponse pour le même produit.
2. Retrouver ou reconstruire les résultats **avant correction** des trois
   questions rénales sur l'ibuprofène ; ces données ne figurent pas dans le
   fichier d'évaluation actuel.
3. Ajouter dix nouvelles questions validées, puis mesurer BM25, sémantique et
   la future recherche hybride sur les 25 questions.
