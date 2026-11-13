# IA frugale et conforme – atelier guidé

Démo de 2 heures pour l'équipe Data Science et IA. On construit pas à pas une petite solution d'IA pour un organisme de
crédit fictif, **Acme Crédit**, et on montre à chaque étape qu'un choix technique peut être à la fois :

- **frugal** : le même résultat (ou un résultat suffisant) avec moins de ressources : temps, données lues, variables, tokens ;
- **prêt pour l'AI Act** : chaque run est mesuré, tracé et documenté dès le départ.

Toutes les données sont synthétiques. Rien ne quitte votre machine.

**Comment suivre la démo, en quatre temps :**

1. [Installer et générer les données](#1-installer-et-générer-les-données) (une seule fois)
2. [Ouvrir le guide d'une étape et le dérouler](#2-dérouler-une-étape) : objectif, code, commandes, snippets SQL
3. [Valider et comprendre le résultat dans le rapport](#3-valider-et-comprendre-le-rapport)
4. [Passer à l'étape suivante](#4-passer-à-létape-suivante)

À garder ouverts pendant la démo : le [glossaire](steps/glossaire.md) (Gini, AUC, fuite, token, RAG…) et le
[dictionnaire des données](steps/donnees.md) (chaque table et chaque fichier, champ par champ).

---

## 1. Installer et générer les données

Prérequis : [uv](https://docs.astral.sh/uv/getting-started/installation/), 8 Go de RAM, macOS, Linux, WSL ou Windows.
Toutes les commandes se lancent **depuis ce dossier** (`frugal-compliant-ai/`).

```bash
uv sync
```

```bash
uv run python -m frugal.data_gen --scale 1
```

Environ 1 minute, ~750 Mo dans `data/`. Machine modeste : `--scale 0.5`.

Ce que fabrique `data_gen` : les données fictives de toute la démo, identiques pour tout le monde (même graine aléatoire).

| Fichier | Contenu | Utilisé à l'étape |
|---|---|---|
| `data/customers`, `credits`, `payments` (`.csv` et `.parquet`) | 202 000 clients, 300 000 crédits, 5,6 millions d'échéances | 1 |
| `data/scoring_features.parquet` | 300 000 dossiers × 80 variables, et la cible « défaut à 12 mois » | 2 |
| `data/rag_docs/` | 40 procédures, fiches produit et FAQ internes | 4a |
| `data/manifest.json` | la description des données ; son empreinte devient la `data_version` notée dans chaque trace | toutes |

Le détail de chaque colonne est dans le [dictionnaire des données](steps/donnees.md).

Des défauts sont glissés exprès, comme dans de vraies données : clients en double, paiements orphelins, revenus
manquants, une variable qui « triche », deux versions d'une même procédure. Les guides montrent où ils se cachent.

> Message `warning: VIRTUAL_ENV=... does not match` : sans gravité, un autre environnement Python est actif.
> Tapez `deactivate` pour le faire disparaître.

---

## 2. Dérouler une étape

Chaque étape a son guide dans `steps/`. Tous suivent le même plan, une section par diapositive :

| Section du guide | Ce qu'on y trouve |
|---|---|
| **1. Objectif** | ce que l'étape montre, en une phrase, et pourquoi c'est utile |
| **2. Le code concerné** | les fichiers et l'extrait de code à montrer |
| **3. Pas à pas** | chaque commande, sa sortie réelle, et ce qu'il faut y lire ; des snippets SQL pour regarder les données |
| **4. Valider dans le rapport** | les lignes du rapport à vérifier et ce qu'elles prouvent |
| **5. La plus-value frugale** | avant / après chiffré, les trois questions, le lien AI Act |
| **6. À vous** | un exercice de 5 minutes, avec la réponse |

| Étape | Guide | Question posée | Avant → après (mesuré) | Durée |
|---|---|---|---|---|
| 0 | [Cadrer](steps/step-0.md) | Qu'est-ce qui est « suffisant » ? | aucun seuil → seuils et budgets écrits | 10 min |
| 1 | [Pipeline de données](steps/step-1.md) | Pourquoi ce script met 25 s ? | 25 s → 0,03 s ; 404 Mo → 20 Mo lus ; même résultat | 20 min |
| 2 | [Modèle ML](steps/step-2.md) | Combien de données et de variables faut-il ? | 79 → 10 variables ; entraînement 3× plus court ; même Gini | 30 min |
| 3 | [Garde-fou](steps/step-3.md) | Comment ne pas perdre le gain au prochain commit ? | aucun contrôle → 9 tests qui passent au rouge si on régresse | 15 min |
| 4 | [RAG et agent de code](steps/step-4.md) | Combien coûte le contexte d'un LLM ? | RAG : 0 % → 92 % de bonnes réponses, tokens ÷ 2 ; agent : 27 000 → 430 tokens par tour | 35 min |
| – | [Synthèse](steps/synthese.md) | Qu'a-t-on économisé, avec quel levier ? | un tableau par étape : gaspillage, levier, pourquoi, gain | 5 min |
| 5 | [Fiche finale](steps/step-5.md) | Peut-on tout justifier sur une page ? | `fiche.md` remplie avec les chiffres du journal | 10 min |

**Explorer les données à tout moment.** L'outil `frugal.sql` lance une requête SQL avec DuckDB et affiche ensuite ce
qu'elle a coûté (temps, lignes parcourues, Mo lus). `customers`, `credits` et `payments` sont déjà définies ; tout autre
fichier (`.parquet`, `.csv`, `.jsonl`) s'interroge par son chemin.

```bash
uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"
```

Mettez la requête entre guillemets doubles et les textes SQL entre guillemets simples : cela marche partout.

---

## 3. Valider et comprendre le rapport

Chaque commande de la démo ajoute une ligne au **journal des runs** (`trace/runs.jsonl`). Le rapport relit ce journal
et affiche, pour chaque étape, l'avant / après et le respect des seuils :

```bash
uv run python -m frugal.report
```

### Lire un bloc du rapport

```
1. Development - delay-summary pipeline                                  <- l'étape
  before: 23.16 s, 6,073,739 rows read, 404 MB                           <- dernier run de la version de départ
  after : 0.029 s, 303,946 rows read, 20 MB                              <- dernier run de la version frugale
  gain  : 813x faster, 20x fewer rows read, same result: True            <- le gain, et la preuve que le résultat n'a pas changé
  run step1_pipeline-20261112T183151673804 | code b48ae7a | data data-900324b1da   <- quel run, quel code, quelles données
  validated by: NOT VALIDATED -> uv run python -m frugal.trace validate <run_id> --by "Name, role"   <- personne n'a encore validé
```

| Ce qu'on lit | Ce qu'il faut vérifier | Pourquoi |
|---|---|---|
| `before` / `after` / `gain` | le gain est réel **et** `same result: True` ou les lignes `[OK]` | une économie qui dégrade la qualité n'en est pas une |
| `[OK]` / `[KO]` | chaque seuil de `requirements.yaml` est respecté | les seuils ont été fixés à l'étape 0, avant de mesurer |
| `code` | la même version pour toutes les étapes | sinon les chiffres ne viennent pas du même code ; relancez l'étape |
| `data` | la même `data_version` partout | sinon les chiffres ne portent pas sur les mêmes données |
| `validated by` | un nom et un rôle | l'AI Act demande un contrôle humain : un run n'est validé que lorsqu'une personne l'a dit |

Si une étape affiche `(no run logged yet)`, lancez ses commandes. Si les versions de code diffèrent d'une étape à l'autre,
relancez les étapes concernées : le rapport prend toujours le dernier run de chaque étape.

### Ce que chaque bloc prouve en termes d'IA frugale

| Bloc | Ressource économisée | Garantie de qualité affichée |
|---|---|---|
| 1. Pipeline | temps (×800), données lues (÷20) | `same result: True` : même sortie que la version de référence |
| 2. Modèle | variables (79 → 10), temps d'entraînement (÷3) | `[OK]` Gini hors période ≥ 0,45, Brier ≤ 0,06 |
| 3. Garde-fou | les régressions futures | `uv run pytest -m perf` vert |
| 4a. RAG | tokens par bonne réponse (÷2,6) | taux de bon document et de faits clés ≥ 0,9 |
| 4b. Agent | tokens de contexte par tour (÷60) | couverture des tâches 100 % |

### Valider un run (contrôle humain)

```bash
uv run python -m frugal.trace list
```

```bash
uv run python -m frugal.trace validate <run_id> --by "Prénom Nom, rôle"
```

La validation est elle-même une ligne du journal : on sait qui a validé quoi, et quand. Relancez `frugal.report` :
la ligne `validated by` affiche le nom.

### Interroger le journal en SQL

Le journal est un fichier JSON Lines : DuckDB le lit directement.

```bash
uv run python -m frugal.sql "SELECT step, count(*) AS n_runs, max(timestamp) AS last_run FROM read_json_auto('trace/runs.jsonl') GROUP BY step ORDER BY step"
```

```
               step  n_runs                  last_run
     step1_pipeline       8 2026-11-12 19:31:51+01:00
     step2_baseline       2 2026-11-12 19:25:37+01:00
        step2_model       6 2026-11-12 19:26:00+01:00
step4_agent_context       3 2026-11-12 19:22:40+01:00
          step4_rag       3 2026-11-12 19:22:37+01:00
         validation       1 2026-11-12 17:42:40+01:00
```

---

## 4. Passer à l'étape suivante

Tout le code est déjà là : **il n'y a rien à changer, ni branche ni version**. Passer à l'étape suivante, c'est ouvrir
le guide suivant (le lien « Étape suivante » est en bas de chaque guide). Chaque guide lance d'abord la version
« avant », puis la version « après ».

Avant de passer, vérifiez trois choses :

1. le bloc de l'étape apparaît dans `uv run python -m frugal.report`, avec le gain et `[OK]` ;
2. vous savez répondre aux **trois questions** : quelle ressource a-t-on économisée ? Était-elle vraiment nécessaire ?
   Qu'a-t-on risqué en échange ?
3. si vous avez modifié `requirements.yaml` pendant un exercice, remettez la valeur d'origine (le guide l'indique).

**Avant une démo devant un public**, lancez une fois toutes les étapes dans l'ordre (1, 2, 4a, 4b), puis
`frugal.report` : tous les blocs sont remplis avec la même version de code.

---

## Pour aller plus loin

### Le contexte : IA frugale et AI Act

**IA frugale.** Concevoir, construire et exploiter un système d'IA avec le strict minimum de ressources nécessaires à
l'usage visé (calcul, mémoire, données, tokens, matériel). La question n'est pas « jusqu'où réduire ? » mais
« combien ça coûte par unité de valeur produite ? ». On mesure ce que l'équipe peut observer : temps, mémoire, lignes
lues, tokens. L'énergie dépend de la puissance et de la durée : réduire le temps et le gaspillage réduit l'énergie.

**AI Act (lecture d'ingénieur, pas un avis juridique).** Un score de crédit est probablement un système **à haut risque**
(solvabilité de personnes physiques) ; l'assistant relève surtout de la transparence. La Conformité et le DPO doivent
confirmer. On transforme les exigences en habitudes d'ingénierie :

- journaliser chaque run (données, code, modèle, paramètres, métriques, qui a validé) ;
- documenter le modèle (`MODEL_CARD.md`, générée à l'étape 2) ;
- garder un humain dans la décision ;
- pouvoir expliquer une réponse après coup (question, sources, versions des documents).

### Casser volontairement le garde-fou (étape 3)

```bash
FRUGAL_REGRESSION=apply uv run pytest -m perf
```

```bash
FRUGAL_REGRESSION=dedup uv run pytest -m perf
```

Windows PowerShell : `$env:FRUGAL_REGRESSION="apply"; uv run pytest -m perf; Remove-Item Env:FRUGAL_REGRESSION`.

### Serveur RAG et LLM interne

`frugal.rag_eval` démarre seul un serveur RAG local. Pour le voir tourner, lancez-le dans un autre terminal :
`uv run python -m frugal.blackbox_rag`.

Par défaut, un simulateur hors ligne (« stub ») joue le rôle du LLM : il est déterministe et estime les tokens
(caractères / 4). Pour brancher le LLM interne : `uv sync --extra live`, puis définissez ces variables (par exemple dans
un fichier `.env` utilisé avec `uv run --env-file .env ...`) :

```
LLM_MODE=live
LLM_BASE_URL=<point d'accès interne>
LLM_MODEL=<nom du modèle>
LLM_API_KEY=<clé>
```

### Plan du dépôt

| Chemin | Rôle |
|---|---|
| `requirements.yaml` | le contrat : seuils de qualité, budgets de ressources, champs de trace ; lu par le code et les tests |
| `src/frugal/` | générateur de données, pipeline, sélection de modèle, mesure, trace, rapport, outil SQL, RAG |
| `steps/` | un guide par étape, la synthèse des leviers (`synthese.md`), le glossaire (`glossaire.md`) et le dictionnaire des données (`donnees.md`) |
| `tests/` | garde-fous de qualité et de performance (`uv run pytest -m perf`) |
| `.gitlab-ci.yml` | le job de CI qui lance le garde-fou |
| `agent_lab/` | tâches et variantes de contexte pour l'agent de code (étape 4b) |
| `AGENTS.md` | fichier de contexte court et versionné pour les agents de code |
| `fiche.md` | la fiche finale, remplie ensemble à l'étape 5 |
| `trace/runs.jsonl` | journal des runs (créé au fil de la démo) |
| `trace/rag_answers.jsonl` | chaque réponse de l'assistant, avec ses sources et les versions des documents |
| `results/` | sorties des runs : résumés du pipeline, grille de sélection, modèle, grille RAG |
| `MODEL_CARD.md` | documentation du modèle, générée par l'étape 2 |
