# Étape 1 – Développement optimisé du pipeline de données (20 min)

Code : `src/frugal/pipeline.py`. Toutes les commandes se lancent depuis la racine du projet (`frugal-compliant-ai/`).
Prérequis : les données sont générées (`uv run python -m frugal.data_gen --scale 1`).

---

## 0. Ce que montre cette étape (à lire avant la démo)

L'étape montre **trois choses**, dans cet ordre :

| # | Message | Comment on le montre |
|---|---|---|
| 1 | **On mesure avant d'optimiser** : l'intuition se trompe souvent sur ce qui coûte | la décomposition du temps du programme lent |
| 2 | **On optimise sans changer le résultat** : un résultat différent est refusé | le test automatique contre une version de référence, et `--compare` |
| 3 | **On trace chaque run** : temps, données lues, version du code, version des données | une ligne par run dans `trace/runs.jsonl` (exigence de traçabilité de l'AI Act) |

**Attention, piège pédagogique.** On pense spontanément que le gain vient du passage **CSV → Parquet**. Ce n'est vrai
que pour les **données lues** (400 Mo → 20 Mo). Pour le **temps**, la lecture des CSV ne pèse que 2 % : 91 % du temps
vient d'une boucle qui envoie **une requête par client**. C'est exactement pour cela qu'on mesure avant de corriger.

| Levier | Ce qu'il réduit | Part du temps du programme lent |
|---|---|---|
| CSV → Parquet, seulement les colonnes utiles | les **données lues** sur le disque (÷ 20) | 2 % |
| Une requête par client (≈ 3 000) → une seule requête | le **temps** | **91 %** |
| Calcul du retard ligne par ligne → une opération SQL | le temps | 4 % |
| Joindre puis filtrer → filtrer puis joindre | les **lignes traitées** | (dans la boucle) |

---

## 1. Les données : à quoi elles ressemblent

Le générateur crée trois tables liées : un client a des crédits, un crédit a des paiements (une ligne par échéance).

| Table | Lignes | Colonnes principales |
|---|---|---|
| `customers` | 202 000 | `customer_id`, `region`, `income_monthly`, `created_at` |
| `credits` | 300 000 | `credit_id`, `customer_id`, `product`, `amount` |
| `payments` | 5 571 739 | `payment_id`, `credit_id`, `due_date` (échéance), `paid_date` (paiement, vide si impayé), `amount_due` |

Chaque table existe en **CSV** (texte, ce que fournit souvent une extraction) et en **Parquet** (format en colonnes,
compressé). Pour les explorer, l'outil `frugal.sql` exécute une requête SQL avec DuckDB et affiche **ce qu'elle a coûté**.
`customers`, `credits` et `payments` désignent les fichiers Parquet ; on peut aussi interroger un fichier par son chemin.

> Mettez la requête entre guillemets doubles et les textes SQL entre guillemets simples : cela marche sous macOS, Linux et Windows.

### Snippet 1 – Les 5 premiers clients
```
uv run python -m frugal.sql "SELECT * FROM customers LIMIT 5"
```
```
 customer_id  birth_year              region income_band  income_monthly  employment created_at
      155828        1965           Occitanie   1500-2500          1805.0         cdi 2020-04-05
        7516        1986    Pays de la Loire   1500-2500          2080.0 sans_emploi 2019-10-04
      187188        1965       Île-de-France       <1500          1184.0    retraite 2014-12-08
```

### Snippet 2 – Les 5 premiers paiements
```
uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"
```
```
 payment_id  credit_id   due_date  paid_date  amount_due  amount_paid
          1          1 2025-12-20 2025-12-18      400.74       400.74
          2          1 2026-01-20        NaT      400.74         0.00
```
Lecture : l'échéance 1 a été payée 2 jours en avance ; l'échéance 2 n'est pas payée (`NaT` = date vide).

### Snippet 3 – CSV ou Parquet : le même calcul, deux formats
```
uv run python -m frugal.sql "SELECT count(*) AS n, avg(amount_due) FROM 'data/payments.csv'"
uv run python -m frugal.sql "SELECT count(*) AS n, avg(amount_due) FROM 'data/payments.parquet'"
```
```
5571739       287.221847
time: median 81.3 ms over 3 runs | scanned: 5,571,739 rows | read from disk: 433.1 MB     <- CSV

5571739       287.221847
time: median 2.4 ms over 3 runs | scanned: 5,571,739 rows | read from disk: 3.2 MB         <- Parquet
```
Même résultat. Le CSV oblige à lire **tout le fichier** (433 Mo), même pour une seule colonne. Le Parquet range les
données par colonne : DuckDB ne lit que `amount_due` (3,2 Mo, **135 fois moins**). C'est le gain « données lues ».

### Snippet 4 – Les pièges cachés dans les données
Clients en double (même identifiant, deux fiches) :
```
uv run python -m frugal.sql "SELECT customer_id, count(*) AS n_rows FROM customers GROUP BY customer_id HAVING count(*) > 1 ORDER BY customer_id LIMIT 5"
```
```
 customer_id  n_rows
          45       2
          82       2
```
Le client 12204 a déménagé : la règle métier dit de garder la fiche la plus récente (Pays de la Loire, pas la Corse).
```
uv run python -m frugal.sql "SELECT * FROM customers WHERE customer_id = 12204"
```
```
 customer_id  birth_year           region income_band  income_monthly employment created_at
       12204        1973            Corse     inconnu             NaN        cdi 2021-03-08
       12204        1973 Pays de la Loire     inconnu             NaN        cdi 2022-09-24
```
Paiements rattachés à un crédit qui n'existe pas (à ignorer) :
```
uv run python -m frugal.sql "SELECT count(*) AS orphan_payments FROM payments p ANTI JOIN credits c USING (credit_id)"
```
```
28176
```

### Snippet 5 – Le volume par région
```
uv run python -m frugal.sql "SELECT region, count(DISTINCT customer_id) AS n_customers FROM customers GROUP BY region ORDER BY n_customers DESC LIMIT 5"
```
La démo travaille sur la Corse (≈ 3 000 clients) pour que la version lente tienne en 30 s.

---

## 2. Le calcul : ce que produit le pipeline

Pour chaque client de Corse, un résumé de ses retards de paiement, qui servira au score de crédit :

| Colonne | Sens |
|---|---|
| `n_credits` | nombre de crédits du client |
| `n_payments` | nombre d'échéances déjà dues (avant le 31/12/2025) |
| `mean_delay_days` / `max_delay_days` | retard moyen / maximal de paiement, en jours (un impayé compte jusqu'au 31/12/2025) |
| `share_late_30` | part des échéances payées avec plus de 30 jours de retard |

```
 customer_id  n_credits  n_payments  mean_delay_days  max_delay_days  share_late_30
          65          3          45            0.000               0          0.000
         289          3          59           28.881             284          0.220
```
Lecture : le client 289 paie en moyenne avec 29 jours de retard, et 22 % de ses échéances dépassent 30 jours de retard.

Règles métier que tout code doit respecter : une seule fiche par client (la plus récente), paiements orphelins ignorés,
retard jamais négatif, échéances après le 31/12/2025 exclues.

---

## 3. La version lente : le code trouvé dans le projet

Extrait de `slow_pipeline` (`src/frugal/pipeline.py`), avec les problèmes annotés :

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

La commande `--version slow` affiche où part le temps :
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
Pourquoi la boucle coûte autant : chaque requête parcourt les 5,6 millions de paiements pour n'en garder que ceux d'un
client. Avec ≈ 3 000 clients, cela fait environ **17 milliards de lignes parcourues** en mémoire.

## 4. La version rapide : le même calcul en une requête

Extrait de `FAST_SQL` (`src/frugal/pipeline.py`) :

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

```
COST (fast)
   time   : median 0.025 s over 5 run(s), peak Python memory 0.3 MB
   read   : 303,946 rows, 20 MB
```
Détail des 303 946 lignes lues : 202 000 clients (pour appliquer la règle « fiche la plus récente »), 5 998 crédits
et seulement **95 948 paiements sur 5,6 millions**. Comme on filtre avant de joindre, DuckDB transmet la liste des crédits
de Corse à la lecture du fichier des paiements, qui ne remonte que les paiements utiles.

---

## 5. Le test : comment on prouve que le résultat n'a pas changé

Le fichier contient une **troisième** version du calcul, `reference_summary` : écrite séparément, simple, jamais
optimisée. Chaque lancement compare sa sortie à cette référence, client par client, colonne par colonne :

```
QUALITY - compared with an independent reference implementation (3,041 customers)
   same result as the reference: YES (max abs diff 0.0e+00)
```
`max abs diff` est le plus grand écart trouvé sur tous les chiffres : 0 veut dire identique.
En cas de différence, le test dit pourquoi (clients en trop, manquants, chiffres différents).

Pour **voir** les deux résultats côte à côte : `uv run python -m frugal.pipeline --compare`
(les résultats complets sont aussi dans `results/summary_slow.csv` et `results/summary_fast.csv`, à ouvrir dans Excel).

## 6. Le monitoring et la trace (AI Act)

Chaque lancement ajoute **une ligne** au journal `trace/runs.jsonl` :

```json
{
  "run_id": "step1_pipeline-20261112T183151673804",
  "timestamp": "2026-11-12T18:31:51+00:00",
  "data_version": "data-900324b1da",        // quelles données
  "code_version": "b48ae7a",                // quel code (commit git)
  "params": {"version": "fast", "region": "Corse", "repeats": 5},
  "metrics": {"median_s": 0.0285, "rows_scanned": 303946, "bytes_read": 20241130,
              "n_customers": 3041, "same_as_reference": true},
  "validated_by": "pending (...)"           // personne n'a encore validé
}
```
- **Monitoring frugal** : le temps et les données lues sont mesurés à chaque run ; on peut suivre leur évolution.
- **Traçabilité AI Act** : on peut toujours dire quel code, sur quelles données, a produit quel chiffre, et qui l'a validé.
  Un score de crédit est probablement un système à haut risque : cette traçabilité fait partie des obligations.

Commandes utiles : `uv run python -m frugal.trace list` (liste des runs) et `uv run python -m frugal.report` (avant / après).

---

## 7. La démo, commande par commande

| # | Je lance | Je montre | Je dis |
|---|---|---|---|
| 1 | Snippets 1, 2, 4 de la section 1 | les données et leurs pièges | « des données réalistes, avec des doublons et des orphelins » |
| 2 | Snippet 3 (CSV puis Parquet) | 433 Mo contre 3,2 Mo lus | « même résultat, 135× moins de données lues » |
| 3 | `uv run python -m frugal.pipeline --version slow` | le bloc COST et la décomposition | question : « qu'est-ce qui coûte le plus ? » puis « 91 % : la boucle, pas le CSV » |
| 4 | `uv run python -m frugal.pipeline --version fast` | COST et QUALITY: YES | « 1 000× plus rapide, 20× moins de données, même résultat » |
| 5 | `uv run python -m frugal.pipeline --compare` | les deux résultats côte à côte | « identique, client par client » |
| 6 | `uv run python -m frugal.report` puis ouvrir `trace/runs.jsonl` | l'avant / après et la trace | « chaque run est mesuré et traçable » |

## 8. À vous (5 min) : une optimisation qui casse le résultat

Un collègue « simplifie » le dédoublonnage des clients. On simule son code, puis on compare :
```
FRUGAL_REGRESSION=dedup uv run python -m frugal.pipeline --version fast --no-trace
uv run python -m frugal.pipeline --compare
```
Windows PowerShell :
```
$env:FRUGAL_REGRESSION="dedup"; uv run python -m frugal.pipeline --version fast --no-trace; Remove-Item Env:FRUGAL_REGRESSION
uv run python -m frugal.pipeline --compare
```
Est-ce plus rapide ? Le résultat est-il identique ? Pourquoi est-ce grave pour un score de crédit ?

<details><summary>Réponse attendue</summary>

Le temps ne change pas, mais le test passe à NO et explique pourquoi :
```
   same result as the reference: NO (max abs diff inf)
   ! 13 customers that should NOT be there, e.g. [12204, 13511, 59965, 67100, 79350]
```
et `--compare` affiche `Identical rows: 3,041 / 3,054 (DIFFERENT)`. Le client 12204 (snippet 4) a déménagé en Pays de
la Loire, mais la version « simplifiée » garde aussi sa vieille fiche Corse. Le score recevrait de mauvaises données
**sans aucun message d'erreur** : seule la comparaison à une référence le révèle.

Pour revenir à un résultat correct : `uv run python -m frugal.pipeline --version fast --no-trace`.
</details>

## 9. Les trois questions
- **Quelle ressource a-t-on économisée ?** Le temps (≈ 1 000×, surtout grâce à la requête unique) et les données lues
  (20× moins, surtout grâce au Parquet et au filtre avant jointure).
- **Était-elle vraiment nécessaire ?** Non : lire 400 Mo et parcourir 17 milliards de lignes pour résumer 3 000 clients.
- **Qu'a-t-on risqué ?** Changer une règle métier sans s'en rendre compte. Parade : la comparaison automatique à une référence.

## Si vous suivez avec les tags git
Au tag `step-1`, seule la version `slow` existe (`fast` affiche « step 1: … write fast_pipeline together ») :
c'est le point de départ avant réécriture. La version `fast` est disponible à partir du tag `step-2` et sur `main`.
