# Étape 3 – Évaluer et ajouter un garde-fou de performance (15 min)

Départ : `git checkout step-3`. Code : `tests/test_guard.py`, `.gitlab-ci.yml`.

## En une phrase
Les seuils et budgets de `requirements.yaml` deviennent des **tests automatiques** : si quelqu'un rend le code plus lent,
plus gourmand ou faux, le test passe au rouge.

## Pourquoi cette étape (ce que j'explique)
- Un gain frugal non protégé disparaît au premier commit d'un collègue pressé. La performance se dégrade en silence,
  un commit à la fois.
- On teste **la qualité et le coût ensemble** : un code plus rapide mais faux doit échouer, un modèle moins cher mais
  sous le seuil aussi.
- On choisit des budgets **fiables**, sinon les tests deviennent instables et l'équipe apprend à les ignorer :
  - le temps est **relatif** à une requête de référence lancée sur la même machine (pas « moins de 2 secondes ») ;
  - les lignes lues et le nombre de variables sont **déterministes** : toujours le même résultat.

## Point de départ
Aucun test. Au tag `step-4`, on trouve les 9 tests du garde-fou et le job de CI.

| Test | Ce qu'il vérifie | Seuil lu dans `requirements.yaml` |
|---|---|---|
| `test_pipeline_same_result_as_reference` | le pipeline donne le résultat de la référence | `quality.pipeline.max_abs_diff_vs_reference` |
| `test_pipeline_time_relative_to_reference` | temps du pipeline / temps d'une requête de référence | `budgets.pipeline.max_time_ratio_vs_reference` (5×) |
| `test_pipeline_rows_read` | part des lignes sources lues | `budgets.pipeline.max_rows_scanned_share` (10 %) |
| `test_pipeline_peak_memory` | mémoire Python au pic | `budgets.pipeline.max_peak_py_mb` (20 Mo) |
| `test_score_quality_out_of_time` | Gini et Brier du modèle sauvegardé | `quality.score.*` |
| `test_score_no_forbidden_feature` | pas de variable qui fuit | `quality.score.forbidden_features` |
| `test_score_cost` | temps d'entraînement et nombre de variables | `budgets.score.*` |
| `test_every_run_is_traced_with_required_fields` | chaque run a ses champs de trace | `trace.required_fields` |
| `test_model_card_matches_last_run` | la model card correspond au dernier modèle | – |

## Démo pas à pas
1. **Je lance** `uv run pytest -m perf -v`.
   **On voit** : tous les tests verts en ~3 s.
2. **J'injecte une régression de performance** (code « simplifié » qui recalcule les retards ligne par ligne) :
   ```
   FRUGAL_REGRESSION=apply uv run pytest -m perf
   ```
   **On voit** : 2 échecs, `pipeline takes 50x the reference query (budget 5.0x)` et
   `peak Python memory 50.9 MB (budget 20 MB)`.
   **Je dis** : « le résultat est toujours juste, mais il coûte 50 fois plus : le garde-fou le voit ».
3. **J'injecte une régression de qualité** (dédoublonnage « simplifié ») :
   ```
   FRUGAL_REGRESSION=dedup uv run pytest -m perf
   ```
   **On voit** : `optimised pipeline changed the result`.
   **Je dis** : « aussi rapide, mais faux : le garde-fou le voit aussi ».
4. **J'ouvre** `.gitlab-ci.yml` : le job `perf-guard` lance la même commande à chaque push, en `allow_failure: true` au début
   (le temps de stabiliser les budgets), puis bloquant. Il garde le journal et la model card comme artefacts.

Windows PowerShell : `$env:FRUGAL_REGRESSION="apply"; uv run pytest -m perf; Remove-Item Env:FRUGAL_REGRESSION`.

## Prédire (question au public)
Un collègue « simplifie » le pipeline. Un test le remarquera-t-il si le code devient 50 fois plus lent mais reste juste ?
S'il reste rapide mais devient faux ?

## Résultat attendu
| Situation | Résultat des tests |
|---|---|
| Code normal | 9 verts |
| `FRUGAL_REGRESSION=apply` (lent, juste) | 2 rouges : temps, mémoire |
| `FRUGAL_REGRESSION=dedup` (rapide, faux) | 1 rouge : résultat différent de la référence |

## Visualiser le gain frugal
- Le passage du vert au rouge **est** la visualisation : le gain des étapes 1 et 2 est maintenant protégé.
- Le détail d'un test : `uv run pytest -m perf -v -s` affiche les temps mesurés et le ratio.
- Le code ajouté : `git diff step-3 step-4 -- tests .gitlab-ci.yml`.

## À vous (5 min)
Baissez `budgets.pipeline.max_time_ratio_vs_reference` dans `requirements.yaml` jusqu'à ce que le test échoue sur votre machine.
Quelle marge est raisonnable ? Pourquoi pas un temps absolu en secondes ?

<details><summary>Réponse attendue</summary>

Le ratio normal est d'environ 3 sur un portable récent ; il échoue vers 2,5 à 3. Un budget à 5 laisse une marge contre le bruit
et attrape quand même une régression ×10. Un temps absolu dépend de la machine : un runner de CI partagé peut être 2 à 3 fois
plus lent qu'un portable, le test deviendrait instable. Le ratio s'annule de la vitesse de la machine. Remettez `5.0` ensuite.
</details>

## Les trois questions
- Ressource économisée : les régressions futures (temps, lignes lues, mémoire, qualité).
- Était-ce nécessaire ? Oui : sans test, le gain des étapes 1 et 2 ne survit pas à quelques mois de maintenance.
- Risque : des tests instables qu'on finit par ignorer. Parade : budgets relatifs et déterministes, médiane sur 5 mesures.

## Lien AI Act
Exactitude et robustesse sont vérifiées à chaque changement, et la CI conserve le journal des runs et la model card comme
preuves.
