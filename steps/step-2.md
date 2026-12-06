# Étape 2 – Choisir le modèle ML selon le coût et la qualité (30 min)

> **En une phrase :** on remplace un modèle « tout, partout » (80 variables, Gini trompeur de 0,91) par **le modèle le
> plus simple qui atteint la qualité requise** : 10 variables, Gini honnête de 0,506, entraînement 3 fois plus court.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## 1. Objectif

- **Le réflexe courant coûte cher** : toutes les données, toutes les variables, le modèle le plus puissant. Le calcul
  n'est qu'une partie du coût : **chaque variable doit être collectée, gouvernée, surveillée et expliquée** au conseiller.
- **Avant de réduire, il faut une évaluation honnête**, sinon on optimise un chiffre faux. Deux pièges classiques :
  une variable qui « triche » (fuite) et un découpage aléatoire alors qu'en production on prédit le futur.
- **Une règle de décision écrite** dans `requirements.yaml` : le modèle le plus simple à 1 point de Gini du meilleur.
  Cette tolérance est une décision métier, pas un choix du data scientist seul.

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `src/frugal/model_select.py` | `--baseline` : le modèle de départ ; sans option : la sélection honnête |
| `data/scoring_features.parquet` | 300 000 dossiers × 80 variables, cible `default_12m` (défaut dans les 12 mois), `snapshot_month` de 1 à 24 |
| `results/model_selection.csv` | toutes les configurations testées, une par ligne |
| `MODEL_CARD.md` | la documentation du modèle, générée à partir du run |

Les trois mécanismes à montrer :

```python
# 1. Détection de fuite : une variable qui prédit presque parfaitement seule est suspecte
auc = univariate_auc(train, feats)
leaks = [f for f, a in auc.items() if a > 0.9]            # -> ['collections_flag_days']

# 2. Découpage hors période : on apprend sur le passé, on teste sur le futur, comme en production
TRAIN_MONTHS, TEST_MONTHS = range(1, 20), range(20, 25)
train, test = df[df.snapshot_month.isin(TRAIN_MONTHS)], df[df.snapshot_month.isin(TEST_MONTHS)]

# 3. Règle de choix : parmi les modèles à moins de `tolerance` du meilleur Gini, le plus simple
def pick_simplest(res, tolerance):                         # tolerance = quality.score.elbow_tolerance_gini
    best = res.loc[res.gini.idxmax()]
    cands = res[res.gini >= best.gini - tolerance].copy()
    cands["simplicity"] = cands.model.map(SIMPLICITY)       # régression logistique avant gradient boosting
    return best, cands.sort_values(["simplicity", "n_features", "n_rows", "fit_s"]).iloc[0]
```

## 3. Pas à pas

### 3.1 Regarder les données du score

Le découpage hors période : mois 1 à 19 pour apprendre, mois 20 à 24 pour tester.

```bash
uv run python -m frugal.sql "SELECT snapshot_month <= 19 AS train, count(*) AS n_rows, round(avg(default_12m), 4) AS default_rate FROM scoring_features GROUP BY train ORDER BY train DESC"
```

```
 train  n_rows  default_rate
     1  237649        0.0582
     0   62351        0.0650
```

(`train` = 1 : mois d'apprentissage. `frugal.sql` n'a chargé que les 2 colonnes nommées dans la requête, sur 82.)

**À lire :** environ 6 % de défauts, un peu plus sur les mois récents. Un modèle testé sur des mois tirés au hasard ne
verrait pas cette dérive ; le test hors période, si.

La variable qui triche, vue en SQL :

```bash
uv run python -m frugal.sql "SELECT default_12m, round(avg(collections_flag_days), 1) AS avg_collections_days, round(avg(n_late_payments_12m), 2) AS avg_late_12m FROM scoring_features GROUP BY default_12m ORDER BY default_12m"
```

```
 default_12m  avg_collections_days  avg_late_12m
           0                   0.1         -0.02
           1                  80.0          0.41
```

**À lire :** `collections_flag_days` (jours passés en recouvrement) vaut 0 pour les bons payeurs et 80 pour les défauts.
Elle « prédit » le défaut parce qu'elle n'est connue **qu'après** lui : en production, au moment de la demande de crédit,
elle n'existe pas encore. C'est une fuite.

### 3.2 Lancer le modèle de départ

Question au public : « un Gini de 0,91 pour un score de crédit, vous le mettriez en production ? »

```bash
uv run python -m frugal.model_select --baseline
```

```
baseline hgb, 240,000 rows x 80 features, random split: gini=0.913
```

**À lire :** trop beau pour être vrai. Toutes les lignes, les 80 variables (dont la fuite), découpage aléatoire.

### 3.3 Lancer la sélection honnête

```bash
uv run python -m frugal.model_select
```

La sortie a quatre blocs, à commenter un par un :

**1. Détection de fuite**

```
collections_flag_days    0.982
debt_to_income           0.642
   -> excluded (AUC > 0.9, known only after default): ['collections_flag_days']
```

**2. Découpage hors période**

```
   with leak    gini=0.612
   without leak gini=0.502 fit=1.6s  <- honest reference
```

**À lire :** le Gini passe de 0,91 à 0,61 en testant sur le futur, puis à 0,50 sans la fuite. **0,502 est la vraie référence.**

**3. Grille lignes × variables** (deux modèles, Gini et temps d'entraînement). Extrait pour le gradient boosting :

```
   hgb - out-of-time Gini (rows x features)
n_features      5       10      15      20      40      79
   5000        0.3124  0.3779  0.3691  0.3660  0.3590  0.3515
   237649      0.4661  0.5062  0.5051  0.5038  0.5039  0.5019
   hgb - fit time, s
   237649      0.421  0.532  0.618  0.766  1.018  1.487
```

**À lire :** au-delà de 10 variables, le Gini ne monte plus, mais le temps d'entraînement, lui, continue de monter.

**4. Choix**

```
Reference: oot_all_rows_all_features  hgb  gini=0.502 fit=1.6s (79 features)
Chosen   : rows_all_feat_10           hgb  gini=0.506 fit=0.5s <- simplest within 1 Gini point of the best
Cheapest within 2 points: rows_20000_feat_10 logreg gini=0.488 fit=0.016s
Chosen vs reference: 69 fewer features, 3.0x less fit time, +0.4 Gini point
```

### 3.4 Voir le plateau en SQL

Toutes les configurations testées sont dans `results/model_selection.csv`. Le meilleur Gini par nombre de variables,
sur toutes les lignes :

```bash
uv run python -m frugal.sql "SELECT model, n_features, round(max(gini), 3) AS best_gini, round(min(fit_s), 3) AS fit_s FROM model_selection WHERE n_rows > 200000 AND config <> 'oot_with_leak' GROUP BY model, n_features ORDER BY model, n_features"
```

```
 model  n_features  best_gini  fit_s
   hgb           5      0.466  0.324
   hgb          10      0.506  0.421
   hgb          15      0.505  0.447
   hgb          20      0.504  0.515
   hgb          40      0.504  0.695
   hgb          79      0.502  1.103
logreg           5      0.453  0.113
logreg          10      0.489  0.209
logreg          20      0.489  0.383
logreg          79      0.489  1.588
```

**À lire :** c'est la courbe du « coude ». De 10 à 79 variables : +0 point de Gini, ×2,6 de temps d'entraînement
(et 69 variables de plus à gouverner). Le fichier peut aussi s'ouvrir dans un tableur pour tracer la courbe.

### 3.5 Ouvrir la model card

Ouvrir `MODEL_CARD.md` : elle est **générée à partir du run**, jamais écrite à la main. Elle contient l'usage prévu, les
données (`data_version`), les variables retenues et exclues, la performance hors période, la règle de choix, les limites
et la commande de validation.

## 4. Valider dans le rapport

```bash
uv run python -m frugal.report
```

```
2. ML model - default-risk score
  starting point: hgb 80 features, random split, Gini 0.913 (inflated: leak + random split)
  chosen: hgb rows_all_feat_10, 10 features
  [OK] Gini out-of-time: 0.506 (>= 0.45)
  [OK] Brier: 0.0556 (<= 0.06)
  [OK] fit time (s): 0.421 (<= 3.0)
  vs reference (all rows, all features): Gini 0.502, fit 1.30 s -> 3.1x less fit time
  excluded: ['collections_flag_days']
  run step2_model-20261112T182600671716 | code 6b7629f | data data-900324b1da
  validated by: NOT VALIDATED -> uv run python -m frugal.trace validate <run_id> --by "Name, role"
```

| Ligne | Ce qu'elle prouve | C'est validé si… |
|---|---|---|
| `starting point` | d'où l'on part, et pourquoi ce chiffre est faux | – |
| `[OK] Gini out-of-time` | la qualité est suffisante, mesurée sur le futur | ≥ `quality.score.min_gini_oot` (0,45) |
| `[OK] Brier` | les probabilités sont bien calibrées | ≤ `quality.score.max_brier` (0,06) |
| `[OK] fit time` | le coût d'entraînement est dans le budget | ≤ `budgets.score.max_fit_s` (3 s) |
| `vs reference` | le gain par rapport au modèle « toutes variables » | Gini égal ou meilleur, temps plus court |
| `excluded` | la fuite a été écartée | contient `collections_flag_days` |

Pour un score de crédit (probablement à haut risque), **validez ce run** devant le public :

```bash
uv run python -m frugal.trace list
```

```bash
uv run python -m frugal.trace validate <run_id du step2_model> --by "Prénom Nom, rôle"
```

Relancez `frugal.report` : la ligne `validated by` affiche le nom.

## 5. La plus-value frugale

| | Départ | Référence honnête | Retenu |
|---|---|---|---|
| Découpage | aléatoire | hors période | hors période |
| Variables | 80 (dont la fuite) | 79 | **10** |
| Gini | 0,913 (faux) | 0,502 | **0,506** |
| Temps d'entraînement | ~2 s | ~1,6 s | **~0,5 s** |
| Données en mémoire | – | 77 Mo | **11 Mo** |

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Temps d'entraînement (÷ 3), mémoire (÷ 7), et surtout 69 variables à collecter, gouverner et surveiller. |
| Était-elle vraiment nécessaire ? | Non : au-delà d'environ 10 variables, le Gini ne progresse plus. |
| Qu'a-t-on risqué ? | Sous-apprendre un segment de clientèle. Parades : test hors période, seuil minimal de Gini, suivi de la dérive. |

**Lien AI Act :** le run est journalisé (données, code, variables, métriques), la `MODEL_CARD.md` est générée à partir
du run, et une personne nommée valide.

## 6. À vous (5 min)

Passez `elbow_tolerance_gini` à `0.02` dans `requirements.yaml` et relancez `uv run python -m frugal.model_select`.
Quel modèle est retenu ? Combien de temps d'entraînement économise-t-il, pour combien de points de Gini ? Qui doit décider ?

<details><summary>Réponse attendue</summary>

Une régression logistique, 20 000 lignes, 10 variables : Gini 0,488, entraînement ~0,02 s, soit environ 30 fois moins
cher que le boosting retenu pour 1,8 point de Gini en moins. Plus simple à expliquer au conseiller. La tolérance est une
décision métier et risques : combien vaut un point de Gini en pertes évitées ?

**Remettez ensuite `0.01` et relancez `uv run python -m frugal.model_select`**, pour que le rapport et les tests portent
sur le modèle de référence.
</details>

---

**Étape précédente :** [Étape 1 – Le pipeline](step-1.md) · **Étape suivante →** [Étape 3 – Le garde-fou](step-3.md)
