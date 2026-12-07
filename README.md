# IA frugale et conforme – atelier guidé

Démo de 2 heures pour l'équipe Data Science et IA. On construit pas à pas une petite solution d'IA pour un organisme de
crédit fictif, **Acme Crédit**, et on montre à chaque étape qu'un choix technique peut être à la fois :

- **frugal** : le même résultat (ou un résultat suffisant) avec moins de ressources : temps, données lues, variables, tokens ;
- **prêt pour l'AI Act** : chaque run est mesuré, tracé et documenté dès le départ.

Toutes les données sont synthétiques. Rien ne quitte votre machine, sauf les questions envoyées au LLM si vous
branchez un vrai modèle (étape 4a).

**Comment suivre la démo, en quatre temps :**

1. [Installer et générer les données](#1-installer-et-générer-les-données) (une seule fois)
2. [Ouvrir le guide d'une étape et le dérouler](#2-dérouler-une-étape) : objectif, code, commandes, snippets SQL
3. [Valider et comprendre le résultat dans le rapport](#3-valider-et-comprendre-le-rapport)
4. [Passer à l'étape suivante](#4-passer-à-létape-suivante)

À garder ouverts pendant la démo : le [glossaire](steps/glossaire.md) (Gini, AUC, fuite, token, RAG…) et le
[dictionnaire des données](steps/donnees.md) (chaque table et chaque fichier, champ par champ).

---

## 1. Installer et générer les données

Prérequis : Python 3.11 ou plus (3.14 conseillé, la version de la plateforme), un terminal bash (Linux, macOS, WSL, terminal JupyterHub), 2 Go de RAM libres et
1 Go de disque. Aucune base de données ni service à installer : le SQL passe par SQLite, inclus dans Python.
Toutes les commandes se lancent **depuis ce dossier** (`frugal-compliant-ai/`).

**Avec [uv](https://docs.astral.sh/uv/getting-started/installation/)** (recommandé) :

```bash
uv sync
```

```bash
uv run python -m frugal.data_gen --scale 1
```

**Sans uv**, avec `venv` et `pip` (fournis avec Python) :

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
export PYTHONPATH="$PWD/src"
```

```bash
python -m frugal.data_gen --scale 1
```

Ensuite, partout dans les guides, **retirez `uv run`** devant les commandes (`uv run python -m frugal.report` devient
`python -m frugal.report`). À chaque nouveau terminal : `source .venv/bin/activate` et `export PYTHONPATH="$PWD/src"`.

Environ 10 secondes, 1,5 Go de RAM au pic, ~900 Mo dans `data/`. Machine ou espace disque modeste : `--scale 0.5`.

Ce que fabrique `data_gen` : les données fictives de toute la démo, identiques pour tout le monde (même graine aléatoire).

| Fichier | Contenu | Utilisé à l'étape |
|---|---|---|
| `data/customers`, `credits`, `payments` (`.csv` et `.parquet`) | 202 000 clients, 300 000 crédits, 5,6 millions d'échéances | 1 |
| `data/frugal.sqlite` | les trois mêmes tables dans une base SQLite, indexée sur les clés de jointure (pour `frugal.sql`) | 1 |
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
| 1 | [Pipeline de données](steps/step-1.md) | Pourquoi ce script met 28 s ? | 28 s → 0,03 s ; 6,1 M → 0,1 M lignes lues ; même résultat | 20 min |
| 2 | [Modèle ML](steps/step-2.md) | Combien de données et de variables faut-il ? | 79 → 10 variables ; entraînement 3× plus court ; même Gini | 30 min |
| 3 | [Garde-fou](steps/step-3.md) | Comment ne pas perdre le gain au prochain commit ? | aucun contrôle → 9 tests qui passent au rouge si on régresse | 15 min |
| 4 | [RAG et agent de code](steps/step-4.md) | Combien coûte le contexte d'un LLM ? | RAG : 0 % → 92 % de bonnes réponses, tokens ÷ 2 ; agent : 33 000 → 430 tokens par tour | 35 min |
| – | [Synthèse](steps/synthese.md) | Qu'a-t-on économisé, avec quel levier ? | un tableau par étape : gaspillage, levier, pourquoi, gain | 5 min |
| 5 | [Fiche finale](steps/step-5.md) | Peut-on tout justifier sur une page ? | `fiche.md` remplie avec les chiffres du journal | 10 min |

**Explorer les données à tout moment.** L'outil `frugal.sql` lance une requête SQL avec SQLite et affiche ensuite ce
qu'elle a coûté (temps, lignes renvoyées) et son plan d'exécution (`SCAN` : toute la table est parcourue ;
`SEARCH ... USING INDEX` : seules les lignes utiles sont lues). Tables disponibles : `customers`, `credits`,
`payments`, `scoring_features`, et les sorties de la démo `runs`, `rag_answers`, `model_selection`, `rag_grid`
(voir le [dictionnaire des données](steps/donnees.md)). Les dates sont du texte `AAAA-MM-JJ`.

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
  before: 27.98 s, 6,073,739 rows read, 304 MB                           <- dernier run de la version de départ
  after : 0.030 s, 105,927 rows read, 22 MB                              <- dernier run de la version frugale
  gain  : 933x faster, 57x fewer rows read, same result: True            <- le gain, et la preuve que le résultat n'a pas changé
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
| 1. Pipeline | temps (×900), lignes lues (÷57) | `same result: True` : même sortie que la version de référence |
| 2. Modèle | variables (79 → 10), temps d'entraînement (÷3) | `[OK]` Gini hors période ≥ 0,45, Brier ≤ 0,06 |
| 3. Garde-fou | les régressions futures | `uv run pytest -m perf` vert |
| 4a. RAG | tokens par bonne réponse (÷2,6) | taux de bon document et de faits clés ≥ 0,9 |
| 4b. Agent | tokens de contexte par tour (÷80) | couverture des tâches 100 % |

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

Le journal est un fichier JSON Lines : `frugal.sql` le charge dans la table `runs`.

```bash
uv run python -m frugal.sql "SELECT step, count(*) AS n_runs, max(timestamp) AS last_run FROM runs GROUP BY step ORDER BY step"
```

```
               step  n_runs                  last_run
     step1_pipeline       8 2026-11-12T18:31:51+00:00
     step2_baseline       2 2026-11-12T18:25:37+00:00
        step2_model       6 2026-11-12T18:26:00+00:00
step4_agent_context       3 2026-11-12T18:22:40+00:00
          step4_rag       3 2026-11-12T18:22:37+00:00
         validation       1 2026-11-12T16:42:40+00:00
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

### Le garde-fou à chaque commit (hook Git)

Le garde-fou se lance tout seul avant chaque commit, sans serveur d'intégration continue. À activer une fois par copie
du dépôt :

```bash
git config core.hooksPath hooks
```

Un commit qui rend le code plus lent, plus gourmand ou faux est alors refusé (`hooks/pre-commit`). Le fichier
`.gitlab-ci.yml` contient le même contrôle sous forme de job de CI, à transmettre à l'équipe qui administre la CI.

### Serveur RAG et LLM interne

`frugal.rag_eval` démarre seul un serveur RAG local. Pour le voir tourner, lancez-le dans un autre terminal :
`uv run python -m frugal.blackbox_rag`.

Par défaut, un simulateur hors ligne (« stub ») joue le rôle du LLM : il est déterministe et estime les tokens
(caractères / 4). Pour brancher un vrai LLM (toute API compatible OpenAI), copiez `.env.example` en `.env`, remplissez-le,
puis lancez les commandes avec `uv run --env-file .env ...` (sans uv : `set -a; source .env; set +a`) :

```
LLM_MODE=live
LLM_BASE_URL=<point d'accès>
LLM_MODEL=<nom du modèle>
LLM_API_KEY=<clé>
LLM_MAX_RPM=<appels par minute autorisés pour ce poste>
```

Aucun paquet supplémentaire. `LLM_MAX_RPM` espace les appels pour rester sous la limite de l'API ; si l'API répond
quand même « trop de requêtes » (429), le client attend et réessaie, jusqu'à 5 fois. Avec une clé partagée, divisez la
limite par le nombre de participants.

**Documents pour un RAG interne.** Pour charger le corpus fictif dans un autre RAG :
`uv run python -m frugal.rag_corpus --out export_rag --format md txt html jsonl` (un ou plusieurs formats).
Le dossier contient aussi `metadata.csv` et un `LISEZMOI.txt` qui dit ce que l'ingestion doit conserver.

### Plan du dépôt

| Chemin | Rôle |
|---|---|
| `requirements.yaml` | le contrat : seuils de qualité, budgets de ressources, champs de trace ; lu par le code et les tests |
| `src/frugal/` | générateur de données, pipeline, sélection de modèle, mesure, trace, rapport, outil SQL, RAG |
| `steps/` | un guide par étape, la synthèse des leviers (`synthese.md`), le glossaire (`glossaire.md`) et le dictionnaire des données (`donnees.md`) |
| `tests/` | garde-fous de qualité et de performance (`uv run pytest -m perf`) |
| `hooks/pre-commit` | le garde-fou lancé avant chaque commit (`git config core.hooksPath hooks`) |
| `.gitlab-ci.yml` | le même garde-fou en job de CI, pour une équipe qui administre une CI |
| `requirements.txt` | les paquets, versions figées, pour une installation sans uv |
| `.env.example` | modèle de configuration du LLM (interne, ou Groq pour l'animateur) |
| `agent_lab/` | tâches et variantes de contexte pour l'agent de code (étape 4b) |
| `AGENTS.md` | fichier de contexte court et versionné pour les agents de code |
| `fiche.md` | la fiche finale, remplie ensemble à l'étape 5 |
| `trace/runs.jsonl` | journal des runs (créé au fil de la démo) |
| `trace/rag_answers.jsonl` | chaque réponse de l'assistant, avec ses sources et les versions des documents |
| `results/` | sorties des runs : résumés du pipeline, grille de sélection, modèle, grille RAG |
| `MODEL_CARD.md` | documentation du modèle, générée par l'étape 2 |
