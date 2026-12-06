# Étape 0 – Cadrer : écrire ce qui est « suffisant » (10 min)

> **En une phrase :** avant toute optimisation, on écrit dans un fichier **la qualité minimale acceptable** (seuils) et
> **les ressources qu'on accepte de dépenser** (budgets). Tout le reste de la démo s'y réfère.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## 1. Objectif

- **Frugal ne veut pas dire « le plus petit possible ».** Cela veut dire le minimum de ressources pour l'usage visé.
  Sans seuil, un modèle plus petit est juste un modèle moins bon ; avec un seuil, c'est un choix défendable.
- **Les seuils s'écrivent avant de mesurer.** Sinon on les ajuste après coup pour que le résultat passe.
- **Pour l'AI Act**, c'est la première pièce de documentation : usage prévu, classification de chaque composant,
  contrôle humain, champs à tracer, dans un fichier versionné avec le code.

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `requirements.yaml` | le contrat : seuils, budgets, champs de trace |
| `src/frugal/config.py` | la fonction `get()` qui lit ce fichier ; aucun seuil n'est écrit en dur dans le code |
| `src/frugal/data_gen.py` | le générateur des données fictives |

Les cinq blocs de `requirements.yaml` :

| Bloc | Contenu | Qui le lit |
|---|---|---|
| `solution` | usage prévu, contrôle humain | les humains, la fiche finale |
| `components` | lecture AI Act de chaque composant | les humains, la fiche finale |
| `quality` | qualité minimale acceptable | `model_select`, `rag_eval`, les tests |
| `budgets` | ressources maximales acceptées | les tests, `rag_eval`, `measure_context` |
| `trace` | champs obligatoires du journal des runs | `frugal.trace`, les tests |

Extrait à montrer, les seuils de qualité et les budgets :

```yaml
quality:                       # en dessous, une option moins chère n'est PAS acceptable
  score:
    min_gini_oot: 0.45          # test hors période, mois 20 à 24
    max_brier: 0.06
    elbow_tolerance_gini: 0.01  # « le modèle le plus simple à 1 point de Gini du meilleur »
    forbidden_features: [collections_flag_days]   # connue seulement après le défaut (fuite)
  pipeline:
    max_abs_diff_vs_reference: 1.0e-9   # optimiser ne doit pas changer le résultat
  rag:
    min_hit_rate: 0.9           # le bon document est parmi les sources
    min_key_facts_found: 0.9    # part des faits clés présents dans la réponse

budgets:                       # ressources maximales (temps, mémoire, lignes, tokens)
  pipeline:
    max_time_ratio_vs_reference: 5.0
    max_rows_scanned_share: 0.10
  score:
    max_fit_s: 3.0
    max_features: 20            # chaque variable doit être collectée, gouvernée, surveillée
  rag:
    max_prompt_tokens_mean: 500
  agent_context:
    max_tokens: 800             # renvoyé à chaque tour de conversation
```

Comment le code s'en sert, par exemple dans un test du garde-fou (`tests/test_guard.py`) :

```python
budget = get("budgets.pipeline.max_time_ratio_vs_reference")   # 5.0, lu dans requirements.yaml
assert ratio <= budget, f"pipeline takes {ratio:.1f}x the reference query (budget {budget}x)"
```

Changer un seuil, c'est donc modifier une ligne de `requirements.yaml` : le code, les tests et le rapport suivent.

## 3. Pas à pas

### 3.1 Générer les données (si ce n'est pas déjà fait)

```bash
uv run python -m frugal.data_gen --scale 1
```

**À lire :** le nombre de lignes générées et la `data_version`. Cette empreinte des données est notée dans chaque trace :
on saura toujours sur quelles données un résultat a été obtenu.

### 3.2 Voir les données d'un coup d'œil

```bash
uv run python -m frugal.sql "SELECT 'customers' AS table_name, count(*) AS n_rows FROM customers UNION ALL SELECT 'credits', count(*) FROM credits UNION ALL SELECT 'payments', count(*) FROM payments"
```

```
table_name  n_rows
 customers  202000
   credits  300000
  payments 5571739

time: median 30.1 ms over 3 runs | rows returned: 3
plan: COMPOUND QUERY | LEFT-MOST SUBQUERY | SCAN main_db.customers USING COVERING INDEX idx_customers_id | UNION ALL | SCAN main_db.credits USING COVERING INDEX idx_credits_customer | UNION ALL | SCAN main_db.payments USING COVERING INDEX idx_payments_credit
```

**À lire :** 6 millions de lignes comptées en 30 ms. Le plan dit `USING COVERING INDEX` : pour compter, SQLite parcourt
l'index (une seule colonne, petite) au lieu de la table entière. C'est un avant-goût de l'étape 1 : la façon dont les
données sont rangées décide de ce qu'on lit.

### 3.3 Lire la classification AI Act

Ouvrir `requirements.yaml`, bloc `components` :

| Composant | Lecture AI Act (d'ingénieur, à confirmer par la Conformité et le DPO) | Conséquences pour l'équipe |
|---|---|---|
| Score de risque de défaut | probablement **à haut risque** (solvabilité de personnes physiques, annexe III 5(b)) | journal des runs, model card, gouvernance des données, contrôle humain, suivi de la qualité |
| Assistant procédures (RAG) | surtout **transparence** | journaliser question, sources et versions des documents ; montrer les sources |
| Agent de code | un **outil** de développement, pas une partie du système livré | fichier de contexte versionné ; le code produit est relu et testé comme le reste |

### 3.4 Lire les seuils et poser la question au public

Montrer le bloc `quality` et demander : « quel Gini hors période accepteriez-vous pour un score de défaut ? 0,3 ? 0,5 ? 0,7 ? »

| Seuil | Valeur | Justification |
|---|---|---|
| `quality.score.min_gini_oot` | 0,45 | niveau d'un score utile pour un conseiller |
| `quality.score.elbow_tolerance_gini` | 0,01 | on accepte 1 point de Gini de moins pour un modèle plus simple |
| `quality.rag.min_hit_rate` | 0,9 | le bon document doit être trouvé 9 fois sur 10 |
| `quality.rag.min_key_facts_found` | 0,9 | la réponse doit contenir les faits clés |
| `budgets.rag.max_prompt_tokens_mean` | 500 | coût par question de l'assistant |
| `budgets.agent_context.max_tokens` | 800 | taille du fichier de contexte de l'agent, renvoyé à chaque tour |

### 3.5 Vérifier que le code lit bien le fichier

```bash
uv run python -c "from frugal.config import get; print(get('quality.score.min_gini_oot'))"
```

```
0.45
```

## 4. Valider dans le rapport

Rien à valider dans le rapport à cette étape : il n'y a encore aucun run. En revanche, toutes les lignes `[OK]` / `[KO]`
qu'on verra plus tard comparent une mesure à **une valeur de ce fichier**. Par exemple, à l'étape 2 :

```
  [OK] Gini out-of-time: 0.506 (>= 0.45)        <- 0.45 vient de quality.score.min_gini_oot
```

## 5. La plus-value frugale

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Aucune encore. Mais les seuils diront plus tard si une économie est acceptable. |
| Était-ce nécessaire ? | Oui : sans seuil, on ne peut ni refuser un modèle trop cher, ni accepter un modèle plus simple. |
| Qu'a-t-on risqué ? | Des seuils trop bas (qualité insuffisante) ou trop hauts (on surdimensionne). Ils se décident avec le métier. |

**Lien AI Act :** usage prévu, classification, contrôle humain et champs de trace sont écrits dans un fichier versionné :
c'est le début de la documentation technique.

## 6. À vous (5 min)

Pour chacun des six seuils du tableau 3.4, proposez votre valeur avec une justification d'une ligne. On compare, on s'accorde.

<details><summary>Réponse attendue</summary>

Toute valeur justifiée convient. L'important est qu'elle soit écrite, versionnée, et décidée avec le métier :
la tolérance de Gini, par exemple, est une décision métier et risques, pas un choix technique.
Si vous avez modifié le fichier, remettez les valeurs d'origine avant l'étape suivante : les chiffres des guides en dépendent.
</details>

---

**Étape suivante →** [Étape 1 – Le pipeline de données](step-1.md)
