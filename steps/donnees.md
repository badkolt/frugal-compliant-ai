# Dictionnaire des données

Toutes les tables et tous les fichiers de la démo, champ par champ. Les termes techniques sont définis dans le
[glossaire](glossaire.md).

Toutes les données sont **synthétiques** : générées par `uv run python -m frugal.data_gen`, identiques pour tout le
monde (graine 42). Les volumes indiqués sont ceux de `--scale 1`.

| Fichier | Contenu | Produit par | Utilisé à l'étape |
|---|---|---|---|
| [`data/customers`](#customers--les-clients) | les clients | `data_gen` | 1 |
| [`data/credits`](#credits--les-crédits) | les crédits | `data_gen` | 1 |
| [`data/payments`](#payments--les-échéances) | les échéances de remboursement | `data_gen` | 1 |
| [`data/scoring_features.parquet`](#scoring_features--la-table-du-score) | la table d'apprentissage du score | `data_gen` | 2 |
| [`data/rag_docs/`](#rag_docs--les-procédures-internes) | les procédures internes et les questions de référence | `data_gen` | 4a |
| [`data/manifest.json`](#manifestjson--la-description-des-données) | la description des données | `data_gen` | toutes |
| [`trace/runs.jsonl`](#tracerunsjsonl--le-journal-des-runs) | le journal des runs | chaque commande | toutes |
| [`trace/rag_answers.jsonl`](#tracerag_answersjsonl--le-journal-des-réponses) | le journal des réponses de l'assistant | `rag_eval` | 4a |
| [`results/`](#results--les-sorties-des-runs) | les sorties des runs | `pipeline`, `model_select`, `rag_eval` | 1, 2, 4a |
| [`requirements.yaml`](#requirementsyaml--le-contrat) | seuils, budgets, champs de trace | écrit à la main | toutes |

Pour voir les colonnes d'une table avec `frugal.sql` (SQLite) :

```bash
uv run python -m frugal.sql "SELECT name, type FROM pragma_table_info('customers')"
```

```bash
uv run python -m frugal.sql "SELECT name, type FROM pragma_table_info('scoring_features')" --max-rows 100
```

Tables de `frugal.sql` : `customers`, `credits`, `payments` (base `data/frugal.sqlite`), `scoring_features` (fichier
Parquet, seules les colonnes nommées dans la requête sont chargées), `runs` (`trace/runs.jsonl`), `rag_answers`
(`trace/rag_answers.jsonl`), `model_selection` et `rag_grid` (`results/`). Les dates sont du texte `AAAA-MM-JJ`.

---

## Les trois tables du pipeline (étape 1)

Un client a des crédits ; un crédit a des échéances. Chaque table existe en `.csv`, en `.parquet` et dans la base SQLite
`data/frugal.sqlite` (indexée sur `customer_id` et `credit_id`), avec le même contenu. Dans `frugal.sql`, les noms
`customers`, `credits` et `payments` désignent les tables de la base SQLite.

```
customers (customer_id) ──< credits (credit_id, customer_id) ──< payments (payment_id, credit_id)
```

### `customers` – les clients

202 000 lignes pour environ 200 000 clients (voir le défaut D1).

| Colonne | Type | Signification | Valeurs |
|---|---|---|---|
| `customer_id` | entier | identifiant du client | **pas unique** : 1 % des clients ont deux fiches (D1) |
| `birth_year` | entier | année de naissance | 1945 à 2003 |
| `region` | texte | région de résidence | 13 régions de métropole ; Île-de-France 19 %, Corse 2 % |
| `income_band` | texte | tranche de revenu mensuel | `<1500`, `1500-2500`, `2500-4000`, `>4000`, `inconnu` |
| `income_monthly` | décimal | revenu mensuel net, en € | vide pour 5 % des clients (D2), qui ont alors `income_band = inconnu` |
| `employment` | texte | situation professionnelle | `cdi` 55 %, `retraite` 18 %, `cdd` 10 %, `independant` 9 %, `sans_emploi` 5 %, `etudiant` 3 % |
| `created_at` | date | date de création de la fiche | sert à départager les doublons : la fiche la plus récente gagne |

### `credits` – les crédits

300 000 lignes, une par crédit.

| Colonne | Type | Signification | Valeurs |
|---|---|---|---|
| `credit_id` | entier | identifiant du crédit (unique) | 1 à 300 000 |
| `customer_id` | entier | le client qui a souscrit | renvoie à `customers.customer_id` |
| `product` | texte | type de crédit | `pret_personnel` 35 %, `revolving` 25 %, `auto` 20 %, `travaux` 12 %, `rachat_credits` 8 % |
| `amount` | décimal | montant emprunté, en € | en moyenne 2 200 € (revolving) à 30 000 € (rachat de crédits) |
| `duration_months` | entier | durée du crédit, en mois | 12 à 84 selon le produit |
| `rate` | décimal | taux annuel | 0,025 à 0,09 ; 0,15 à 0,21 pour le revolving |
| `start_date` | date | date de début | 2023 à 2025 |
| `status` | texte | état du crédit à la date d'extraction (31/03/2026) | `en_cours`, `solde` (remboursé), `defaut` |

### `payments` – les échéances

5 571 739 lignes, une par échéance mensuelle (une échéance = un remboursement attendu).

| Colonne | Type | Signification | Valeurs |
|---|---|---|---|
| `payment_id` | entier | identifiant de l'échéance (unique) | |
| `credit_id` | entier | le crédit concerné | renvoie à `credits.credit_id` ; **0,5 % ne correspondent à aucun crédit** (orphelins, D4) |
| `due_date` | date | date à laquelle le paiement est attendu | février 2023 à mars 2026 |
| `paid_date` | date | date à laquelle le client a payé | **vide si impayé** (459 146 échéances) ; 0,3 % sont payées 5 à 13 mois **avant** l'échéance, une anomalie (D3) |
| `amount_due` | décimal | montant attendu, en € | la mensualité du crédit |
| `amount_paid` | décimal | montant réellement payé, en € | 0 si impayé ; la moitié de `amount_due` pour 2 % des paiements (paiement partiel) |

**Retard d'une échéance** (calculé par le pipeline) : `max(0, (paid_date ou 31/12/2025) − due_date)` en jours. Un
impayé compte jusqu'au 31/12/2025, la date de référence ; les échéances postérieures sont exclues.

### Les défauts glissés dans les données

| Code | Défaut | Où | Règle à appliquer |
|---|---|---|---|
| D1 | clients en double, parfois avec une autre région (déménagement) | `customers` | garder la fiche au `created_at` le plus récent |
| D2 | revenus manquants | `customers.income_monthly`, `scoring_features.income_monthly` | ne pas supprimer ces clients ; la régression logistique remplace le revenu manquant par la médiane, le gradient boosting gère les valeurs manquantes tel quel |
| D3 | paiements enregistrés longtemps avant l'échéance | `payments.paid_date` | le retard n'est jamais négatif : `max(0, …)` |
| D4 | paiements orphelins | `payments.credit_id` | les écarter (la jointure avec `credits` le fait) |
| D6 | une variable qui fuit | `scoring_features.collections_flag_days` | l'exclure du modèle |
| D7 | deux versions d'une même procédure | `rag_docs/PROC-REMB-ANTICIPE-2021` et `-2025` | filtrer par date de mise à jour |

---

## `scoring_features` – la table du score (étape 2)

`data/scoring_features.parquet` : 300 000 dossiers de crédit × 80 variables, plus la cible. Une ligne = la photo d'un
dossier un mois donné. Indépendante des trois tables de l'étape 1.

Les variables sont **simulées et centrées réduites** (moyenne 0, écart-type 1), sauf `income_monthly` et
`collections_flag_days`. Leurs valeurs ne sont donc pas en unités réelles : seul leur pouvoir de prédiction compte.

### Colonnes techniques et cible

| Colonne | Signification |
|---|---|
| `row_id` | identifiant de la ligne |
| `snapshot_month` | mois de la photo, de 1 à 24. Mois 1 à 19 : apprentissage ; mois 20 à 24 : test hors période |
| `default_12m` | **la cible** : 1 si défaut dans les 12 mois, 0 sinon. 5,8 % sur les mois d'apprentissage, 6,5 % sur les mois de test |

### Les 10 variables informatives (celles qui prédisent vraiment le défaut)

| Variable | Signification métier | Effet sur le risque |
|---|---|---|
| `debt_to_income` | taux d'endettement (mensualités / revenu) | plus il est haut, plus le risque monte (la plus prédictive) |
| `n_late_payments_12m` | nombre de retards de paiement sur 12 mois | ↑ |
| `utilization_rate` | part utilisée des crédits renouvelables | ↑ |
| `tenure_months` | ancienneté du client, en mois | ↓ |
| `income_stability` | stabilité des revenus | ↓ |
| `n_credit_inquiries_6m` | demandes de crédit sur 6 mois | ↑ |
| `revolving_share` | part du revolving dans l'encours | ↑ |
| `age_oldest_credit` | ancienneté du plus vieux crédit | ↓ |
| `savings_ratio` | taux d'épargne | ↓ |
| `income_monthly` | revenu mensuel en € (vide pour 5 % des lignes, D2) | ↓ |

### Les 69 autres variables

| Famille | Nombre | Exemple | Ce qu'elles apportent |
|---|---|---|---|
| Quasi-doublons `_3m_avg` | 10 | `debt_to_income_3m_avg` | la même information moyennée sur 3 mois : corrélée à plus de 0,9 avec l'originale, rien de plus |
| Quasi-doublons `_v2` | 10 | `debt_to_income_v2` | une seconde version de la même information : rien de plus |
| Bruit `bureau_var_XX` | 17 | `bureau_var_00` | données de bureau de crédit sans lien avec le défaut |
| Bruit `app_var_XX` | 16 | `app_var_16` | données du formulaire de demande sans lien avec le défaut |
| Bruit `behav_var_XX` | 16 | `behav_var_11` | données de comportement sans lien avec le défaut |

C'est ce qui rend la démo parlante : 10 variables portent l'information, les 69 autres coûtent sans rien apporter.

### La variable qui fuit

| Variable | Signification | Pourquoi elle est interdite |
|---|---|---|
| `collections_flag_days` | nombre de jours passés en recouvrement | on n'entre en recouvrement **qu'après** un défaut : elle vaut 0 pour presque tous les bons payeurs et 80 jours en moyenne pour les défauts. AUC seule : 0,98. Au moment d'une demande de crédit, elle est inconnue (D6) |

---

## `rag_docs/` – les procédures internes (étape 4a)

40 documents Markdown (30 procédures, 7 fiches produit, 3 FAQ) et le fichier des questions de référence.

### Un document

Chaque fichier commence par un en-tête, puis le texte :

```
---
doc_id: PROC-REMB-ANTICIPE-2025
doc_type: procedure
updated: 2025-02-15
---
# Remboursement anticipé (procédure en vigueur)
Le client qui souhaite solder son crédit avant terme ...
```

| Champ | Signification | Valeurs |
|---|---|---|
| `doc_id` | identifiant du document | préfixe `PROC-` (procédure), `FICHE-` (fiche produit), `FAQ-` |
| `doc_type` | type de document, utilisable comme filtre | `procedure`, `fiche_produit`, `faq` |
| `updated` | date de dernière mise à jour, utilisable comme filtre | ex. `2025-02-15` |

Le moteur RAG découpe chaque document en passages d'environ 300 mots (les sources), notés `DOC-ID#n` (`#0` = premier passage).

### `golden_questions.json` – les 12 questions de référence

| Champ | Signification | Exemple (Q01) |
|---|---|---|
| `qid` | identifiant de la question | `Q01` |
| `question_vague` | la question telle qu'un conseiller la pose aujourd'hui | « Combien coûte un remboursement anticipé ? » |
| `question_precise` | la même question avec le vocabulaire des documents | « Quelle est l'indemnité de remboursement anticipé en vigueur depuis 2025… » |
| `filters` | les filtres adaptés | `{"updated_after": "2025-01-01"}` |
| `expected_doc_ids` | le ou les documents qui contiennent la réponse | `["PROC-REMB-ANTICIPE-2025"]` |
| `key_facts` | les faits que la réponse doit contenir | `["0,5 %", "150 €"]` |

---

## `manifest.json` – la description des données

`data/manifest.json` décrit les données générées. Son empreinte devient la `data_version` notée dans chaque trace.

| Champ | Signification |
|---|---|
| `generator` | le programme qui a produit les données (`frugal.data_gen`) |
| `scale` | le facteur de taille choisi (`--scale`) |
| `seed` | la graine aléatoire (42) : mêmes données pour tout le monde |
| `tables` | le nombre de lignes de chaque table et le nombre de documents |

---

## `trace/runs.jsonl` – le journal des runs

Une ligne JSON par run, ajoutée par chaque commande de la démo. Les champs marqués ★ sont obligatoires
(`trace.required_fields` de `requirements.yaml`) ; un test vérifie leur présence.

### Les champs communs

| Champ | Signification | Exemple |
|---|---|---|
| `run_id` ★ | identifiant unique : étape + date et heure | `step1_pipeline-20261112T183151673804` |
| `timestamp` ★ | date et heure du run (UTC) | `2026-11-12T18:31:51+00:00` |
| `step` ★ | l'étape | `step1_pipeline`, `step2_baseline`, `step2_model`, `step4_rag`, `step4_agent_context`, `validation` |
| `data_version` ★ | empreinte des données utilisées | `data-900324b1da` |
| `code_version` ★ | commit git du code ; `-dirty` si modifié sans commit | `b48ae7a` |
| `model` ★ | le modèle utilisé, ou `none` | `hgb`, `logreg`, `stub` |
| `params` ★ | les paramètres du run (voir ci-dessous) | `{"version": "fast", "region": "Corse"}` |
| `metrics` ★ | les résultats mesurés (voir ci-dessous) | `{"median_s": 0.0285, ...}` |
| `validated_by` ★ | qui a validé ; `pending (...)` tant que personne ne l'a fait | `pending (utilisateur)` |
| `python` | version de Python | `3.14.10` |

### `params` et `metrics` selon l'étape

| Étape | `params` | `metrics` |
|---|---|---|
| `step1_pipeline` | `version` (`slow` / `fast`), `region`, `repeats` (nombre de mesures) | `median_s`, `p90_s` (temps), `peak_py_mb` (mémoire), `rows_scanned`, `bytes_read` (données lues), `n_customers`, `same_as_reference` (résultat identique à la référence) |
| `step2_baseline` | `features`, `split` (`random`) | `gini`, `ks`, `brier`, `fit_s` (temps d'entraînement), `n_rows`, `n_features` |
| `step2_model` | `config` (configuration retenue), `features` (liste), `n_rows`, `train_months`, `test_months`, `elbow_tolerance_gini`, `seed` | `gini`, `ks`, `brier`, `fit_s`, `predict_s_per_10k` (temps de prédiction pour 10 000 dossiers), `peak_py_mb`, `best_config` et `best_gini` (le meilleur modèle de la grille), `fit_ratio_best_vs_chosen` ; champ en plus : `excluded_features` (les fuites écartées) |
| `step4_rag` | `formulations`, `small_top_k` | pour chaque formulation : `hit_rate`, `key_facts`, `ok`, `prompt_tokens_mean`, `prompt_tokens_max`, `tokens_per_ok` ; champ en plus : `answers_log` |
| `step4_agent_context` | `usage` (développeurs, conversations, tours) | pour chaque variante : `tokens`, `coverage`, `tokens_per_week` |
| `validation` | – | – ; champs en plus : `validates` (le run validé), `note` ; `validated_by` contient le nom et le rôle |

Exemple de lecture en SQL (les champs imbriqués se lisent avec `json_extract`) :

```bash
uv run python -m frugal.sql "SELECT run_id, json_extract(params, '$.version') AS version, json_extract(metrics, '$.median_s') AS median_s, json_extract(metrics, '$.rows_scanned') AS rows_scanned FROM runs WHERE step = 'step1_pipeline'"
```

---

## `trace/rag_answers.jsonl` – le journal des réponses

Une ligne JSON par réponse de l'assistant (12 questions × 4 formulations à chaque `rag_eval`). C'est ce qui permet
d'expliquer une réponse après coup.

| Champ | Signification |
|---|---|
| `timestamp` | date et heure de la réponse |
| `qid` | la question de référence concernée |
| `question` | le texte exact envoyé |
| `filters` | les filtres utilisés (`updated_after`, `doc_type`), vides si aucun |
| `top_k` | le nombre de sources demandé, ou `server default` (6) |
| `sources` | les passages reçus, dans l'ordre (`DOC-ID#n`) |
| `document_versions` | la date `updated` de chaque document source |
| `answer` | la réponse rédigée |
| `prompt_tokens` | les tokens envoyés au LLM |
| `usage_estimated` | `true` si les tokens sont estimés (simulateur, caractères / 4) |

---

## `results/` – les sorties des runs

| Fichier | Produit par | Contenu |
|---|---|---|
| `summary_slow.csv`, `summary_fast.csv` | `pipeline --version slow / fast` | le résumé des retards par client (colonnes ci-dessous) |
| `model_selection.csv` | `model_select` | une ligne par configuration testée (colonnes ci-dessous) |
| `model.pkl` | `model_select` | le modèle retenu, sauvegardé (lu par les tests) |
| `rag_grid.csv` | `rag_eval` | une ligne par question × formulation (colonnes ci-dessous) |

### `summary_*.csv` – le résumé des retards

Une ligne par client de la région traitée (Corse : 3 041 clients).

| Colonne | Signification |
|---|---|
| `customer_id` | le client |
| `n_credits` | nombre de crédits |
| `n_payments` | nombre d'échéances dues avant le 31/12/2025 |
| `mean_delay_days` | retard moyen, en jours |
| `max_delay_days` | retard maximal, en jours |
| `share_late_30` | part des échéances avec plus de 30 jours de retard (0 à 1) |

### `model_selection.csv` – la grille de sélection

| Colonne | Signification |
|---|---|
| `config` | nom de la configuration : `oot_with_leak`, `oot_all_rows_all_features` (référence), `rows_<n>_feat_<k>` (n lignes, k variables ; `all` = toutes) |
| `model` | `logreg` (régression logistique) ou `hgb` (gradient boosting) |
| `n_rows` | lignes d'apprentissage |
| `n_features` | nombre de variables |
| `gini`, `ks`, `brier` | qualité sur les mois de test (20 à 24) |
| `fit_s` | temps d'entraînement, en secondes |
| `predict_s_per_10k` | temps de prédiction pour 10 000 dossiers |
| `train_mb` | taille des données d'apprentissage en mémoire, en Mo |

### `rag_grid.csv` – le détail des essais RAG

| Colonne | Signification |
|---|---|
| `qid` | la question |
| `formulation` | `vague`, `precise`, `precise_filter`, `precise_filter_small_k` |
| `hit` | le bon document est-il parmi les sources ? |
| `facts_found` | part des faits clés présents dans la réponse (0 à 1) |
| `diagnosis` | `ok`, `retrieval` ou `generation` |
| `prompt_tokens` | tokens envoyés |
| `latency_ms` | temps de réponse, en millisecondes |
| `n_sources` | nombre de sources reçues |
| `sources` | les documents sources, séparés par des espaces |

---

## `requirements.yaml` – le contrat

| Bloc | Champs | Signification |
|---|---|---|
| `solution` | `name`, `owner`, `intended_use`, `human_oversight` | à quoi sert la solution, qui en est responsable, comment l'humain garde la main |
| `components` | pour chaque composant : `type`, `ai_act_reading`, `consequences` | la lecture AI Act et ce qu'elle implique |
| `quality.score` | `min_gini_oot` 0,45 ; `max_brier` 0,06 ; `elbow_tolerance_gini` 0,01 ; `forbidden_features` | qualité minimale du score |
| `quality.pipeline` | `max_abs_diff_vs_reference` 1e-9 | le pipeline optimisé doit donner le même résultat |
| `quality.rag` | `min_hit_rate` 0,9 ; `min_key_facts_found` 0,9 | qualité minimale de l'assistant |
| `quality.agent_context` | `min_fact_coverage` 1,0 | le fichier de contexte doit couvrir tous les faits |
| `budgets.pipeline` | `max_time_ratio_vs_reference` 5 ; `max_rows_scanned_share` 0,10 ; `max_peak_py_mb` 20 | ressources maximales du pipeline |
| `budgets.score` | `max_fit_s` 3 ; `max_features` 20 | ressources maximales du score |
| `budgets.rag` | `max_prompt_tokens_mean` 500 ; `max_prompt_tokens_per_question` 800 ; `default_top_k` 3 | ressources maximales de l'assistant |
| `budgets.agent_context` | `max_tokens` 800 | taille maximale du fichier de contexte |
| `trace` | `file`, `required_fields`, `rag_answer_fields` | où est le journal et quels champs sont obligatoires |
