# Étape 1 – Le pipeline de données : mesurer, optimiser, prouver, tracer (20 min)

> **En une phrase :** un script met 25 secondes à résumer les retards de paiement de 3 000 clients ; on mesure où part
> le temps, on le réécrit pour qu'il prenne 0,03 seconde et lise 20 fois moins de données, on prouve que le résultat est
> identique, et chaque run est tracé.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## 1. Objectif

L'étape montre **trois choses**, dans cet ordre :

| # | Message | Comment on le montre |
|---|---|---|
| 1 | **On mesure avant d'optimiser** : l'intuition se trompe souvent sur ce qui coûte | la décomposition du temps de la version lente |
| 2 | **On optimise sans changer le résultat** : un résultat différent est refusé | la comparaison automatique à une version de référence, et `--compare` |
| 3 | **On trace chaque run** : temps, données lues, version du code, version des données | une ligne par run dans `trace/runs.jsonl` (traçabilité AI Act) |

**Le piège pédagogique.** On pense spontanément que le gain vient du passage **CSV → Parquet**. C'est vrai pour les
**données lues** (404 Mo → 20 Mo). Mais pour le **temps**, la lecture des CSV ne pèse que 2 % : 91 % du temps vient
d'une boucle qui envoie **une requête par client**. C'est précisément pour cela qu'on mesure avant de corriger.

| Levier | Ce qu'il réduit | Part du temps de la version lente |
|---|---|---|
| CSV → Parquet, seulement les colonnes utiles | les **données lues** sur le disque (÷ 20) | 2 % |
| Une requête par client (≈ 3 000) → une seule requête | le **temps** | **91 %** |
| Retard calculé ligne par ligne → une opération SQL | le temps | 4 % |
| Joindre puis filtrer → filtrer puis joindre | les **lignes traitées** | (dans la boucle) |

## 2. Le code concerné

Fichier : `src/frugal/pipeline.py`. Il contient trois versions du même calcul :

| Fonction | Rôle |
|---|---|
| `slow_pipeline` | le code trouvé dans le projet (version « avant ») |
| `fast_pipeline` / `FAST_SQL` | la version optimisée (version « après ») |
| `reference_summary` | une version écrite séparément, simple, jamais optimisée : sert à prouver que le résultat n'a pas changé |

**Ce que calcule le pipeline.** Pour chaque client de Corse, un résumé de ses retards de paiement, qui servira au score :

| Colonne | Sens |
|---|---|
| `n_credits` | nombre de crédits du client |
| `n_payments` | nombre d'échéances déjà dues (avant le 31/12/2025) |
| `mean_delay_days` / `max_delay_days` | retard moyen / maximal en jours (un impayé compte jusqu'au 31/12/2025) |
| `share_late_30` | part des échéances payées avec plus de 30 jours de retard |

Règles métier que tout code doit respecter : une seule fiche par client (la plus récente), paiements orphelins ignorés,
retard jamais négatif, échéances après le 31/12/2025 exclues.

**La version lente**, avec ses problèmes annotés (extrait de `slow_pipeline`) :

```python
# (1) lit les 3 fichiers CSV en entier, toutes les colonnes : 404 Mo
customers = pd.read_csv(data / "customers.csv", parse_dates=["created_at"])
credits = pd.read_csv(data / "credits.csv", parse_dates=["start_date"])
payments = pd.read_csv(data / "payments.csv", parse_dates=["due_date", "paid_date"])
...
# (2) une requête par client : ~3 000 requêtes, chacune parcourt les 5,6 millions de paiements
for cid in sorted(cohort["customer_id"].unique()):
    p = con.execute("""
        SELECT DISTINCT *                  -- (3) toutes les colonnes, dédoublonnage inutile
        FROM payments p
        JOIN credits cr ON p.credit_id = cr.credit_id
        WHERE cr.customer_id = ?
    """, [int(cid)]).df()
    # (4) le retard calculé ligne par ligne en Python
    p["delay_days"] = p.apply(lambda r: max(0, (... - r["due_date"]).days), axis=1)
```

**La version rapide**, le même calcul en une seule requête (extrait de `FAST_SQL`) :

```sql
WITH cust AS (                 -- règle : une fiche par client, la plus récente
    SELECT customer_id, region
    FROM read_parquet('data/customers.parquet')          -- Parquet, 2 colonnes seulement
    QUALIFY row_number() OVER (PARTITION BY customer_id ORDER BY created_at DESC) = 1
),
cohort AS (SELECT customer_id FROM cust WHERE region = 'Corse'),
cred AS (                      -- on filtre AVANT de joindre
    SELECT credit_id, customer_id
    FROM read_parquet('data/credits.parquet')
    WHERE customer_id IN (SELECT customer_id FROM cohort)
),
pay AS (                       -- retard calculé en SQL, jamais négatif ; orphelins écartés par la jointure
    SELECT c.customer_id, p.credit_id,
           greatest(0, date_diff('day', p.due_date, coalesce(p.paid_date, DATE '2025-12-31'))) AS delay_days
    FROM read_parquet('data/payments.parquet') p
    JOIN cred c USING (credit_id)
    WHERE p.due_date <= DATE '2025-12-31'
)
SELECT customer_id, count(DISTINCT credit_id) AS n_credits, count(*) AS n_payments,
       avg(delay_days) AS mean_delay_days, max(delay_days) AS max_delay_days,
       avg((delay_days > 30)::DOUBLE) AS share_late_30
FROM pay GROUP BY customer_id ORDER BY customer_id     -- une seule requête pour tous les clients
```

## 3. Pas à pas

### 3.1 Regarder les données

Trois tables liées : un client a des crédits, un crédit a des paiements (une ligne par échéance). Chacune existe en
**CSV** (texte, ce que fournit souvent une extraction) et en **Parquet** (format en colonnes, compressé).

```bash
uv run python -m frugal.sql "SELECT * FROM customers LIMIT 5"
```

```
 customer_id  birth_year              region income_band  income_monthly  employment created_at
      155828        1965           Occitanie   1500-2500          1805.0         cdi 2020-04-05
        7516        1986    Pays de la Loire   1500-2500          2080.0 sans_emploi 2019-10-04
      187188        1965       Île-de-France       <1500          1184.0    retraite 2014-12-08
```

```bash
uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"
```

```
 payment_id  credit_id   due_date  paid_date  amount_due  amount_paid
          1          1 2025-12-20 2025-12-18      400.74       400.74
          2          1 2026-01-20        NaT      400.74         0.00
```

**À lire :** l'échéance 1 a été payée 2 jours en avance ; l'échéance 2 n'est pas payée (`NaT` = date vide).

### 3.2 CSV ou Parquet : le même calcul, deux formats

```bash
uv run python -m frugal.sql "SELECT count(*) AS n, avg(amount_due) FROM 'data/payments.csv'"
```

```bash
uv run python -m frugal.sql "SELECT count(*) AS n, avg(amount_due) FROM 'data/payments.parquet'"
```

```
5571739       287.221847
time: median 81.3 ms over 3 runs | scanned: 5,571,739 rows | read from disk: 433.1 MB     <- CSV

5571739       287.221847
time: median 2.4 ms over 3 runs | scanned: 5,571,739 rows | read from disk: 3.2 MB         <- Parquet
```

**À lire :** même résultat. Le CSV oblige à lire **tout le fichier** (433 Mo), même pour une seule colonne. Le Parquet
range les données par colonne : DuckDB ne lit que `amount_due` (3,2 Mo, **135 fois moins**). C'est le gain « données lues ».

### 3.3 Les pièges cachés dans les données

Clients en double (même identifiant, deux fiches) :

```bash
uv run python -m frugal.sql "SELECT customer_id, count(*) AS n_rows FROM customers GROUP BY customer_id HAVING count(*) > 1 ORDER BY customer_id LIMIT 5"
```

```
 customer_id  n_rows
          45       2
          82       2
```

Le client 12204 a déménagé : la règle métier dit de garder la fiche la plus récente (Pays de la Loire, pas la Corse).

```bash
uv run python -m frugal.sql "SELECT * FROM customers WHERE customer_id = 12204"
```

```
 customer_id  birth_year           region income_band  income_monthly employment created_at
       12204        1973            Corse     inconnu             NaN        cdi 2021-03-08
       12204        1973 Pays de la Loire     inconnu             NaN        cdi 2022-09-24
```

Paiements rattachés à un crédit qui n'existe pas (à ignorer) :

```bash
uv run python -m frugal.sql "SELECT count(*) AS orphan_payments FROM payments p ANTI JOIN credits c USING (credit_id)"
```

```
28176
```

Le volume par région (la démo travaille sur la Corse, ≈ 3 000 clients, pour que la version lente tienne en 30 s) :

```bash
uv run python -m frugal.sql "SELECT region, count(DISTINCT customer_id) AS n_customers FROM customers GROUP BY region ORDER BY n_customers DESC LIMIT 5"
```

### 3.4 Lancer la version lente et lire où part le temps

Question au public avant de lancer : « qu'est-ce qui coûte le plus : lire les CSV, la boucle, ou le calcul ligne par ligne ? »

```bash
uv run python -m frugal.pipeline --version slow
```

La sortie a trois blocs : **OUTPUT** (le résultat), **COST** (ce qu'il a coûté), **QUALITY** (est-il juste ?).

```
COST (slow)
   time   : median 26.504 s over 1 run(s)
   read   : 6,073,739 rows, 404 MB
   where the time goes (last run):
      1. read the 3 CSV files (all columns)      0.51 s    2%
      2. one query per customer (N+1)           24.07 s   91%
      3. delay computed row by row (apply)       0.95 s    4%
      4. the rest                                0.97 s    4%
```

**À lire :** 91 % du temps est dans la boucle, pas dans le CSV. Chaque requête parcourt les 5,6 millions de paiements
pour n'en garder que ceux d'un client : avec ≈ 3 000 clients, environ **17 milliards de lignes parcourues** en mémoire.

### 3.5 Lancer la version rapide

```bash
uv run python -m frugal.pipeline --version fast
```

```
COST (fast)
   time   : median 0.025 s over 5 run(s), peak Python memory 0.3 MB
   read   : 303,946 rows, 20 MB

QUALITY - compared with an independent reference implementation (3,041 customers)
   same result as the reference: YES (max abs diff 0.0e+00)
```

**À lire :**
- **COST** : 1 000 fois plus rapide, 20 fois moins de données lues. Les 303 946 lignes lues : 202 000 clients (pour
  appliquer la règle « fiche la plus récente »), 5 998 crédits et seulement **95 948 paiements sur 5,6 millions**.
  Comme on filtre avant de joindre, DuckDB ne remonte du fichier des paiements que ceux des crédits de Corse.
- **QUALITY** : la sortie est comparée, client par client et colonne par colonne, à `reference_summary`.
  `max abs diff` est le plus grand écart trouvé : 0 veut dire identique. En cas de différence, la sortie dit pourquoi
  (clients en trop, manquants, chiffres différents).

### 3.6 Voir les deux résultats côte à côte

```bash
uv run python -m frugal.pipeline --compare
```

**À lire :** les 5 premiers clients, version lente et version rapide sur la même ligne, puis
`Identical rows: 3,041 / 3,041 (IDENTICAL)`. Les résultats complets sont dans `results/summary_slow.csv` et
`results/summary_fast.csv`, à ouvrir dans un tableur.

### 3.7 Voir la trace des runs

Chaque lancement a ajouté une ligne au journal `trace/runs.jsonl`. Pour la lire en SQL :

```bash
uv run python -m frugal.sql "SELECT timestamp, params.version, metrics.median_s, metrics.rows_scanned, metrics.same_as_reference, code_version, data_version FROM read_json_auto('trace/runs.jsonl') WHERE step = 'step1_pipeline' ORDER BY timestamp DESC LIMIT 5"
```

```
                timestamp version  median_s  rows_scanned  same_as_reference code_version    data_version
2026-11-12 19:31:51+01:00    fast    0.0285        303946               True      b48ae7a data-900324b1da
2026-11-12 19:25:28+01:00    slow   23.1601       6073739               True      6b7629f data-900324b1da
```

Une ligne complète du journal, commentée :

```json
{
  "run_id": "step1_pipeline-20261112T183151673804",
  "timestamp": "2026-11-12T18:31:51+00:00",
  "data_version": "data-900324b1da",        // quelles données
  "code_version": "b48ae7a",                // quel code (commit git ; « -dirty » si modifié sans commit)
  "params": {"version": "fast", "region": "Corse", "repeats": 5},
  "metrics": {"median_s": 0.0285, "rows_scanned": 303946, "bytes_read": 20241130,
              "n_customers": 3041, "same_as_reference": true},
  "validated_by": "pending (...)"           // personne n'a encore validé
}
```

- **Monitoring frugal** : le temps et les données lues sont mesurés à chaque run ; on peut suivre leur évolution.
- **Traçabilité AI Act** : on peut toujours dire quel code, sur quelles données, a produit quel chiffre, et qui l'a validé.

## 4. Valider dans le rapport

```bash
uv run python -m frugal.report
```

```
1. Development - delay-summary pipeline
  before: 23.16 s, 6,073,739 rows read, 404 MB
  after : 0.029 s, 303,946 rows read, 20 MB
  gain  : 813x faster, 20x fewer rows read, same result: True
  run step1_pipeline-20261112T183151673804 | code b48ae7a | data data-900324b1da
  validated by: NOT VALIDATED -> uv run python -m frugal.trace validate <run_id> --by "Name, role"
```

| Ligne | Ce qu'elle prouve | C'est validé si… |
|---|---|---|
| `before` / `after` | le coût avant et après, sur les mêmes données | `after` est nettement plus bas sur le temps **et** les lignes lues |
| `gain` | le facteur de gain | `same result: True` : sans cela, le gain ne compte pas |
| `run … code … data` | quel run, quel code, quelles données | `data` est la `data_version` actuelle (en-tête du rapport) |
| `validated by` | qui a validé | un nom et un rôle, après `frugal.trace validate` |

Le facteur exact varie selon la machine (de ×600 à ×1 000) : seul l'ordre de grandeur compte.

## 5. La plus-value frugale

| | Avant | Après | Levier principal |
|---|---|---|---|
| Temps | 25 s | 0,03 s | une seule requête au lieu d'une par client |
| Données lues | 404 Mo, 6,1 M lignes | 20 Mo, 0,3 M lignes | Parquet, colonnes utiles, filtrer avant de joindre |
| Résultat | – | identique | comparaison automatique à `reference_summary` |

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Le temps (≈ 1 000×, surtout grâce à la requête unique) et les données lues (÷ 20, grâce au Parquet et au filtre avant jointure). Moins de temps de calcul, c'est aussi moins d'énergie. |
| Était-elle vraiment nécessaire ? | Non : lire 400 Mo et parcourir 17 milliards de lignes pour résumer 3 000 clients. |
| Qu'a-t-on risqué ? | Changer une règle métier sans s'en rendre compte. Parade : la comparaison automatique à une référence. |

**Lien AI Act :** chaque run est journalisé avec la version du code et des données ; un humain nommé le valide.

## 6. À vous (5 min) : une optimisation qui casse le résultat

Un collègue « simplifie » le dédoublonnage des clients. On simule son code, puis on compare :

```bash
FRUGAL_REGRESSION=dedup uv run python -m frugal.pipeline --version fast --no-trace
```

```bash
uv run python -m frugal.pipeline --compare
```

Windows PowerShell : `$env:FRUGAL_REGRESSION="dedup"; uv run python -m frugal.pipeline --version fast --no-trace; Remove-Item Env:FRUGAL_REGRESSION`

Est-ce plus rapide ? Le résultat est-il identique ? Pourquoi est-ce grave pour un score de crédit ?

<details><summary>Réponse attendue</summary>

Le temps ne change pas, mais le contrôle passe à NO et explique pourquoi :

```
   same result as the reference: NO (max abs diff inf)
   ! 13 customers that should NOT be there, e.g. [12204, 13511, 59965, 67100, 79350]
```

et `--compare` affiche `Identical rows: 3,041 / 3,054 (DIFFERENT)`. Le client 12204 (section 3.3) a déménagé en Pays de
la Loire, mais la version « simplifiée » garde aussi sa vieille fiche Corse. Le score recevrait de mauvaises données
**sans aucun message d'erreur** : seule la comparaison à une référence le révèle.

Pour revenir à un résultat correct : `uv run python -m frugal.pipeline --version fast`.
</details>

---

**Étape précédente :** [Étape 0 – Cadrer](step-0.md) · **Étape suivante →** [Étape 2 – Le modèle ML](step-2.md)
