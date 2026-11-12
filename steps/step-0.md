# Étape 0 – Cadrer le cas (10 min)

Départ : `git checkout step-0`. Fichier : `requirements.yaml`.

## En une phrase
On écrit **ce qui est suffisant** (seuils de qualité) et **ce qu'on accepte de dépenser** (budgets) avant toute optimisation.

## Pourquoi cette étape (ce que j'explique)
- « Frugal » ne veut pas dire « le plus petit possible ». Ça veut dire **le minimum de ressources pour l'usage visé**.
  Sans seuil, un modèle plus petit est juste un modèle moins bon ; avec un seuil, c'est un choix défendable.
- Les seuils sont écrits **avant** les mesures : sinon on les ajuste après coup pour que le résultat passe.
- Pour l'AI Act, c'est la première pièce de documentation : usage prévu, classification des composants,
  contrôle humain, champs à tracer, dans un fichier versionné.

## Point de départ
`requirements.yaml` contient la description de la solution, la lecture AI Act des trois composants, et des seuils
dont six sont encore vides (`null # TODO step 0`).

| Bloc du fichier | Contenu | Qui le lit |
|---|---|---|
| `solution` | usage prévu, contrôle humain | les humains, la fiche |
| `components` | lecture AI Act de chaque composant | les humains, la fiche |
| `quality` | qualité minimale acceptable | `model_select`, `rag_eval`, les tests |
| `budgets` | ressources maximales acceptées | les tests, `rag_eval`, `measure_context` |
| `trace` | champs obligatoires du journal | `frugal.trace`, les tests |

## Démo pas à pas
1. **Je lance** (une fois) `uv run python -m frugal.data_gen --scale 1`.
   **On voit** : le nombre de lignes générées et une `data_version`.
   **Je dis** : « données fictives, identiques pour tous ; la `data_version` est notée dans chaque trace pour savoir sur
   quelles données un résultat a été obtenu ».
2. **J'ouvre** `requirements.yaml` et je lis le bloc `components`.
   **Je dis** : « le score de crédit est probablement à haut risque au sens de l'AI Act ; l'assistant relève surtout de la
   transparence ; l'agent de code est un outil, pas une partie du système livré. Lecture d'ingénieur, à confirmer par la
   Conformité et le DPO ».
3. **Je montre** les `null` : « on va décider ensemble ce qui est suffisant ».

## Prédire (question au public)
- Quel composant est probablement **à haut risque** ? Lequel relève surtout de la transparence ?
- Quel Gini hors période accepteriez-vous pour un score de défaut ? 0,3 ? 0,5 ? 0,7 ?

## Résultat attendu
Les six valeurs remplies (c'est le contenu du tag `step-1`) :

| Seuil | Valeur convenue | Justification |
|---|---|---|
| `quality.score.min_gini_oot` | 0,45 | niveau d'un score utile pour un conseiller |
| `quality.score.elbow_tolerance_gini` | 0,01 | on accepte 1 point de Gini de moins pour un modèle plus simple |
| `quality.rag.min_hit_rate` | 0,9 | le bon document doit être trouvé 9 fois sur 10 |
| `quality.rag.min_key_facts_found` | 0,9 | la réponse doit contenir les faits clés |
| `budgets.rag.max_prompt_tokens_mean` | 500 | coût par question de l'assistant |
| `budgets.agent_context.max_tokens` | 800 | taille du fichier de contexte de l'agent, renvoyé à chaque tour |

## Visualiser la modification
```
git diff step-0 step-1
```
Seules les six lignes de `requirements.yaml` changent : c'est tout le résultat de l'étape.

## À vous (5 min)
Proposez une valeur pour chaque `null`, avec une justification d'une ligne en commentaire. On compare, on s'accorde.

<details><summary>Réponse attendue</summary>

Toute valeur justifiée convient. L'important est qu'elle soit écrite, versionnée, et décidée avec le métier
(la tolérance de Gini est une décision métier + risques, pas un choix technique).
</details>

## Les trois questions
- Ressource économisée : aucune encore. Mais les seuils diront plus tard si une économie est acceptable.
- Était-ce nécessaire ? Oui : sans seuil, on ne peut ni refuser un modèle trop cher, ni accepter un modèle plus simple.
- Risque : des seuils trop bas (qualité insuffisante) ou trop hauts (on surdimensionne).

## Lien AI Act
Usage prévu, classification, contrôle humain et champs de trace sont écrits dans un fichier versionné :
c'est le début de la documentation technique.
