# Étape 3 – Protéger le gain : un garde-fou qualité + performance (15 min)

> **En une phrase :** les seuils et budgets de `requirements.yaml` deviennent des **tests automatiques** ; si quelqu'un
> rend le code plus lent, plus gourmand ou faux, le test passe au rouge et le commit est refusé.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## 1. Objectif

- **Un gain frugal non protégé disparaît** au premier commit d'un collègue pressé. La performance se dégrade en silence,
  un commit à la fois.
- **On teste la qualité et le coût ensemble** : un code plus rapide mais faux doit échouer ; un modèle moins cher mais
  sous le seuil aussi.
- **On choisit des budgets fiables**, sinon les tests deviennent instables et l'équipe apprend à les ignorer :
  - le temps est **relatif** à une requête de référence lancée sur la même machine, pas « moins de 2 secondes » ;
  - les lignes lues et le nombre de variables sont **déterministes** : toujours le même résultat.

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `tests/test_guard.py` | les 9 tests du pipeline (étape 1) et du modèle (étape 2) |
| `tests/test_rag_guard.py`, `tests/test_agent_context.py` | les tests de l'étape 4 (RAG, contexte de l'agent) |
| `hooks/pre-commit` | le hook Git qui lance les tests avant chaque commit |
| `.gitlab-ci.yml` | le même contrôle en job de CI, pour une équipe qui administre une CI |
| `requirements.yaml` | les seuils et budgets que lisent les tests |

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

Le test du temps, à montrer : il mesure **un rapport**, pas une durée.

```python
def test_pipeline_time_relative_to_reference(data):
    ref = measure(lambda: pipeline.reference_workload(data), repeats=5)    # une requête fixe, même machine
    cand = measure(lambda: pipeline.build_summary(data), repeats=5)        # le pipeline à protéger
    ratio = cand.median_s / ref.median_s                                   # médiane de 5 mesures : peu de bruit
    budget = get("budgets.pipeline.max_time_ratio_vs_reference")           # 5.0
    assert ratio <= budget, f"pipeline takes {ratio:.1f}x the reference query (budget {budget}x)"
```

Le hook Git (`hooks/pre-commit`), à montrer : il lance les tests avant chaque commit et refuse le commit s'ils échouent.
Pas de serveur : il tourne sur le poste, à activer une fois par copie du dépôt.

```bash
git config core.hooksPath hooks
```

```bash
if ! "${run[@]}" -m pytest -m perf -q; then
    echo "Commit blocked: the guard failed (slower, heavier or wrong)."
    exit 1
fi
```

Le même contrôle peut tourner en CI (`.gitlab-ci.yml`), quand une équipe administre la CI :

```yaml
perf-guard:
  script:
    - uv sync --frozen
    - uv run python -m frugal.data_gen --scale 0.2     # petites données : le job reste rapide
    - uv run python -m frugal.model_select
    - uv run pytest -m perf -v
  artifacts:            # le journal des runs et la model card sont des preuves : on les garde
    when: always
    paths: [trace/runs.jsonl, MODEL_CARD.md, results/model_selection.csv]
  allow_failure: true   # non bloquant le temps de stabiliser les budgets, puis bloquant
```

## 3. Pas à pas

### 3.1 Lancer le garde-fou : tout est vert

```bash
uv run pytest -m perf -v -s
```

```
tests/test_guard.py::test_pipeline_same_result_as_reference PASSED
tests/test_guard.py::test_pipeline_time_relative_to_reference
reference median=0.010s p90=0.011s peak_py_mem=0.0MB (n=5)
candidate median=0.031s p90=0.033s peak_py_mem=0.0MB (n=5)
ratio 3.2 (budget 5.0)
PASSED
...
13 passed
```

**À lire :** le pipeline prend 3 fois le temps de la requête de référence ; le budget est 5. La marge absorbe le bruit
de mesure, mais une régression ×10 sera attrapée.

### 3.2 Casser la performance : code juste mais 40 fois plus lent

Question au public : « un collègue “simplifie” le pipeline ; il devient 40 fois plus lent mais reste juste. Un test le verra-t-il ? »

```bash
FRUGAL_REGRESSION=apply uv run pytest -m perf
```

```
FAILED tests/test_guard.py::test_pipeline_time_relative_to_reference - pipeline takes 39x the reference query (budget 5.0x)
FAILED tests/test_guard.py::test_pipeline_peak_memory - peak Python memory 48.7 MB (budget 20 MB)
2 failed, 11 passed
```

**À lire :** le résultat est toujours juste, mais il coûte 40 fois plus. Le garde-fou le voit.
`FRUGAL_REGRESSION=apply` simule ce collègue : le retard est recalculé ligne par ligne en Python au lieu d'une opération sur toute la colonne.

### 3.3 Casser la qualité : code rapide mais faux

```bash
FRUGAL_REGRESSION=dedup uv run pytest -m perf
```

```
FAILED tests/test_guard.py::test_pipeline_same_result_as_reference - optimised pipeline changed the result
```

**À lire :** aussi rapide, mais faux (c'est l'exercice de l'étape 1). Le garde-fou le voit aussi.

### 3.4 Le commit refusé

Avec le hook activé, la même régression bloque le commit :

```bash
FRUGAL_REGRESSION=apply git commit -am "simplification du pipeline"
```

```
2 failed, 11 passed

Commit blocked: the guard failed (slower, heavier or wrong).
Fix the code, or discuss the budget in requirements.yaml. Never delete a failing test.
```

**À lire :** le gain ne peut plus disparaître en silence : il faudrait contourner le hook exprès (`--no-verify`), ce
qui se voit en revue de code.

### 3.5 Vérifier que le journal est complet

Un des tests vérifie que chaque run contient les champs exigés par `trace.required_fields`. Pour le voir en SQL :

```bash
uv run python -m frugal.sql "SELECT step, count(*) AS n_runs, count(DISTINCT code_version) AS n_code_versions, count(DISTINCT data_version) AS n_data_versions FROM runs GROUP BY step ORDER BY step"
```

```
               step  n_runs  n_code_versions  n_data_versions
     step1_pipeline       8                5                1
        step2_model       6                4                1
          step4_rag       3                2                1
```

**À lire :** une seule version des données partout (tous les chiffres portent sur les mêmes données) ; plusieurs
versions du code, car le code a évolué. Pour chaque chiffre, on sait retrouver le code exact qui l'a produit.

## 4. Valider dans le rapport

Le rapport ne relance pas les tests (ils prennent quelques secondes et dépendent de la machine) : il le rappelle.

```
3. Guard - `uv run pytest -m perf` (run it; budgets in requirements.yaml)
```

| Ce qu'on vérifie | C'est validé si… |
|---|---|
| `uv run pytest -m perf` | `13 passed` |
| `FRUGAL_REGRESSION=apply` | 2 échecs : temps et mémoire |
| `FRUGAL_REGRESSION=dedup` | 1 échec : résultat différent de la référence |
| un commit avec régression, hook activé | `Commit blocked` |

La validation de cette étape, c'est **le passage du vert au rouge** quand on casse volontairement quelque chose.

## 5. La plus-value frugale

| Situation | Résultat des tests |
|---|---|
| Code normal | 13 verts |
| `FRUGAL_REGRESSION=apply` (lent, juste) | 2 rouges : temps, mémoire |
| `FRUGAL_REGRESSION=dedup` (rapide, faux) | 1 rouge : résultat différent de la référence |

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Les régressions futures : temps, lignes lues, mémoire, qualité. |
| Était-ce nécessaire ? | Oui : sans test, le gain des étapes 1 et 2 ne survit pas à quelques mois de maintenance. |
| Qu'a-t-on risqué ? | Des tests instables qu'on finit par ignorer. Parade : budgets relatifs et déterministes, médiane sur 5 mesures. |

**Lien AI Act :** exactitude et robustesse sont vérifiées à chaque commit ; le journal des runs et la model card,
versionnés avec le code, en sont les preuves.

## 6. À vous (5 min)

Baissez `budgets.pipeline.max_time_ratio_vs_reference` dans `requirements.yaml` jusqu'à ce que le test échoue sur
votre machine. Quelle marge est raisonnable ? Pourquoi pas un temps absolu en secondes ?

<details><summary>Réponse attendue</summary>

Le ratio normal est d'environ 3 sur un portable récent ; le test échoue vers 2,5 à 3. Un budget à 5 laisse une marge
contre le bruit et attrape quand même une régression ×10. Un temps absolu dépend de la machine : un serveur de calcul
partagé (JupyterHub, CI) peut être 2 à 3 fois plus lent qu'un portable, et sa vitesse varie avec la charge des autres
utilisateurs ; le test deviendrait instable. Le ratio, lui, ne dépend pas de la vitesse
de la machine. **Remettez `5.0` ensuite.**
</details>

---

**Étape précédente :** [Étape 2 – Le modèle ML](step-2.md) · **Étape suivante →** [Étape 4 – RAG et agent de code](step-4.md)
