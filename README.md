# IA frugale et conforme – atelier guidé

Démo guidée de 2 heures pour l'équipe Data Science et IA. On construit pas à pas une petite solution d'IA pour un organisme de crédit fictif (« Acme Crédit »). À chaque étape, on montre comment un choix technique peut être à la fois **frugal** (moins de ressources pour le même résultat) et **prêt pour l'AI Act européen** (traces et documentation dès le départ).

Toutes les données sont synthétiques. Aucune donnée client réelle n'est utilisée, et rien ne quitte votre machine.

## Essayer la démo en 5 minutes

Prérequis : [uv](https://docs.astral.sh/uv/getting-started/installation/) installé, 8 Go de RAM, Windows, WSL, Linux ou macOS. Toutes les commandes se lancent **depuis la racine du projet** (`frugal-compliant-ai/`), dans un terminal.

**1. Installer et générer les données** (une seule fois, environ 1 minute) :

```
uv sync
uv run python -m frugal.data_gen --scale 1
```

**2. Lancer chaque étape** (la branche `main` contient la version finale) :

| # | Commande | Ce que vous voyez | Durée |
|---|---|---|---|
| 1 | `uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"` | explorer les données avec DuckDB (et ce que coûte chaque requête) | 1 s |
| 1 | `uv run python -m frugal.pipeline --version slow` | le pipeline de départ : temps, lignes lues, où part le temps | ~30 s |
| 1 | `uv run python -m frugal.pipeline --version fast` | le pipeline optimisé : ~1000× plus rapide, même résultat | 1 s |
| 1 | `uv run python -m frugal.pipeline --compare` | les deux résultats côte à côte, client par client | 1 s |
| 2 | `uv run python -m frugal.model_select --baseline` | le modèle naïf : Gini 0,91, trop beau pour être vrai | 20 s |
| 2 | `uv run python -m frugal.model_select` | la sélection honnête : fuite détectée, grille, modèle retenu, `MODEL_CARD.md` | 30 s |
| 3 | `uv run pytest -m perf` | le garde-fou qualité + performance : tout est vert | 5 s |
| 4a | `uv run python -m frugal.rag_eval` | l'assistant RAG : questions vagues vs précises, tokens | 5 s |
| 4b | `uv run python agent_lab/measure_context.py` | le coût du contexte d'un agent de code | 1 s |
| 5 | `uv run python -m frugal.report` | tous les chiffres pour la fiche, lus dans le journal des runs | 1 s |

**3. Casser volontairement le garde-fou** (étape 3) et le voir échouer :

```
# macOS, Linux, WSL
FRUGAL_REGRESSION=apply uv run pytest -m perf     # code 50× plus lent, même résultat
FRUGAL_REGRESSION=dedup uv run pytest -m perf     # code « simplifié », résultat faux
```

```
# Windows PowerShell
$env:FRUGAL_REGRESSION="apply"; uv run pytest -m perf; Remove-Item Env:FRUGAL_REGRESSION
```

**4. Valider un run comme le ferait un humain responsable** :

```
uv run python -m frugal.trace list
uv run python -m frugal.trace validate <run_id> --by "Prénom Nom, rôle"
```

**Pour présenter la démo** : [steps/README.md](steps/README.md) donne le déroulé complet (objectif, résultat attendu et
façon de visualiser le gain de chaque étape), puis un guide détaillé par étape : ce qu'on lance, ce qu'on voit, ce qu'on dit.
Pour suivre l'atelier dans l'ordre : `git checkout step-0`, puis [steps/step-0.md](steps/step-0.md).

## Objectif

Imaginer une solution d'IA à la fois frugale et conforme. Elle comporte trois parties :

1. un **score de risque de défaut** (ML classique) ;
2. un **assistant qui aide les conseillers à trouver les procédures internes** (RAG) ;
3. le **code** des deux, développé avec un agent de code.

Le conseiller garde la décision finale.

## Ce qu'on attend de vous

- Suivre la démo sur votre machine, une étape à la fois.
- **Prédire avant que la mesure s'affiche** : le formateur demande ce que vous attendez, puis lance la commande.
- Faire le court exercice « À vous » de chaque étape (environ 5 minutes).
- À la fin, remplir ensemble `fiche.md` : la fiche qui décrit la solution, son budget de ressources, son seuil de qualité et ses traces.

Vous n'êtes pas obligé de finir chaque étape. Si vous prenez du retard, passez au tag de l'étape suivante et continuez de là.

## Lien avec l'IA frugale

Définition de travail : l'IA frugale consiste à concevoir, construire et exploiter des systèmes d'IA avec le strict minimum de ressources nécessaires à l'usage visé (calcul, mémoire, données, tokens, matériel), sur tout le cycle de vie. La question n'est jamais « jusqu'où peut-on réduire le modèle ? » mais « combien ça coûte, par unité de valeur produite ? ».

Dans cet atelier, les ressources sont mesurées par des indicateurs que l'équipe peut réellement observer : temps d'exécution, mémoire, lignes lues, tokens. L'énergie dépend de la puissance et de la durée : réduire le temps et le gaspillage réduit donc l'énergie. On raisonne sur l'énergie sans la mesurer, car l'équipe n'a pas accès aux serveurs GPU.

| Étape | Gaspillage visé | Levier frugal |
|---|---|---|
| 1. Développement | Calculs et lectures inutiles | Profiler, puis optimiser à résultat identique |
| 2. Modèle ML | Données, variables et complexité au-delà du besoin | Courbes d'apprentissage et règle « le modèle le plus simple à 1 point de Gini du meilleur » |
| 3. Garde-fou | Gains perdus au commit suivant | Budgets de performance dans les tests et la CI |
| 4a. RAG | Contexte trop large ou mal ciblé | Questions précises, filtres, moins de tokens |
| 4b. Agent de code | Contexte répété à chaque conversation | Fichier de contexte court et versionné |

Après chaque étape, on pose les trois mêmes questions : quelle ressource a-t-on économisée ? Était-elle vraiment nécessaire ? Qu'a-t-on risqué en échange ?

## Lien avec l'AI Act (lecture d'ingénieur)

Ceci n'est pas un avis juridique. Un score de crédit est probablement un système **à haut risque** (évaluation de la solvabilité de personnes physiques) ; l'assistant relève surtout de la transparence. La Conformité et le DPO doivent confirmer. Ce que l'on fait ici, c'est transformer des exigences en habitudes d'ingénierie :

- journaliser chaque run (version des données, modèle, paramètres, métriques, qui a validé) ;
- documenter le modèle (`MODEL_CARD.md`) ;
- garder un humain dans la décision ;
- pouvoir expliquer une réponse après coup (question, sources, versions des documents).

## Programme

| Étape | Durée | Contenu | Guide |
|---|---|---|---|
| 0 | 10 min | Cadrer le cas, classer les composants, fixer les seuils | [step-0.md](steps/step-0.md) |
| 1 | 20 min | Développement optimisé du pipeline de données | [step-1.md](steps/step-1.md) |
| 2 | 30 min | Choisir le modèle ML selon le coût et la qualité | [step-2.md](steps/step-2.md) |
| 3 | 15 min | Évaluer et ajouter un garde-fou de performance | [step-3.md](steps/step-3.md) |
| 4 | 35 min | Optimiser le contexte d'un RAG et d'un agent de code | [step-4.md](steps/step-4.md) |
| 5 | 10 min | Remplir la fiche « frugal et conforme » | [step-5.md](steps/step-5.md) |

## Détails pratiques

**Changer d'étape.** Chaque étape commence à un tag git : `git checkout step-<n>`. Si git refuse parce que vous avez modifié un fichier (par exemple `requirements.yaml`) : `git stash`, puis `git checkout step-<n>`. Les données, le journal des runs et les résultats ne sont pas versionnés : ils survivent au changement de tag. Pour revenir à la version finale : `git checkout main`.

**Données.** La génération prend environ 10 s et 2 Go de RAM (`data/`, ~750 Mo sur disque). Machine plus modeste : `--scale 0.5`.

**Serveur RAG.** `uv run python -m frugal.rag_eval` démarre seul le serveur RAG local en arrière-plan. Pour le voir tourner, lancez-le dans un autre terminal : `uv run python -m frugal.blackbox_rag`.

**LLM interne.** Par défaut, un simulateur hors ligne (« stub ») répond : il est déterministe et estime les tokens (caractères / 4). Pour utiliser le LLM interne, lancez d'abord `uv sync --extra live`, puis définissez ces variables, par exemple dans un fichier `.env` utilisé avec `uv run --env-file .env ...` :

```
LLM_MODE=live
LLM_BASE_URL=<point d'accès interne>
LLM_MODEL=<nom du modèle>
LLM_API_KEY=<clé>
```

## Plan du dépôt

| Chemin | Rôle |
|---|---|
| `requirements.yaml` | Seuils de qualité, budgets, champs de trace |
| `src/frugal/` | Générateur de données, pipeline, sélection de modèle, aides de mesure et de trace, client LLM, RAG boîte noire |
| `steps/` | Déroulé de la démo (`steps/README.md`) et un guide par étape : objectif, démo pas à pas, résultat attendu, visualisation du gain, « À vous » |
| `agent_lab/` | Tâches de code et variantes de contexte pour l'étape 4b |
| `AGENTS.md` | Fichier de contexte court et versionné pour les agents de code (écrit à l'étape 4b) |
| `MODEL_CARD.md` | Documentation du modèle, générée par l'étape 2 à partir du run (non versionnée ; conservée comme artefact de CI) |
| `tests/` | Garde-fous de qualité et de performance |
| `.gitlab-ci.yml` | Job de CI qui lance le garde-fou |
| `trace/runs.jsonl` | Journal des runs, créé au fil de l'atelier |
| `trace/rag_answers.jsonl` | Chaque réponse de l'assistant avec ses sources et les versions des documents |
| `results/` | Sorties des runs (grille de sélection, grille RAG, modèle sauvegardé) |
| `fiche.md` | La fiche finale, remplie ensemble |

## Tags des étapes

| Tag | Contenu |
|---|---|
| `step-0` | Socle, générateur de données, seuils vides, pipeline lent |
| `step-1` | Seuils convenus à l'étape 0 |
| `step-2` | Pipeline optimisé ; point de départ de la sélection de modèle (`--baseline` seulement) |
| `step-3` | Sélection honnête du modèle et génération de la model card |
| `step-4` | Garde-fou (`tests/`, CI) ; évaluation du RAG ; `agent_lab/` sans `AGENTS.md` |
| `step-5` | `AGENTS.md`, garde-fous RAG et contexte, `frugal.report` |
