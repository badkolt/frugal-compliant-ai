# Déroulé de la démo – vue d'ensemble

Ce dossier contient un guide par étape. Chaque guide suit le même plan, pour pouvoir présenter sans improviser :

1. **En une phrase** – ce que l'étape montre.
2. **Pourquoi cette étape** – ce que j'explique au public.
3. **Point de départ** – ce qu'on trouve dans le code au début.
4. **Démo pas à pas** – ce que je lance, ce qu'on voit à l'écran, ce que je dis.
5. **Résultat attendu** – les chiffres avant / après.
6. **Visualiser le gain frugal** – où regarder pour voir la différence (chiffres, fichiers, code).
7. **À vous** – l'exercice de 5 minutes, avec la réponse attendue.
8. **Les trois questions** et **le lien AI Act**.

## Le fil rouge

Acme Crédit (fictif) veut aider ses conseillers avec deux outils d'IA : un **score de risque de défaut** et un
**assistant qui retrouve les procédures internes**. Le code est écrit avec l'aide d'un **agent de code**.
À chaque étape, on montre qu'on peut obtenir **le même résultat (ou un résultat suffisant) avec moins de ressources**,
et qu'on garde **des traces** pour pouvoir l'expliquer plus tard (AI Act).

La méthode est toujours la même :
**seuil écrit → mesure avant → un levier → mesure après → vérification de la qualité → trace**.

## Les étapes en un coup d'œil

| Étape | Question posée | Commande clé | Avant → après (mesuré) | Où voir le gain |
|---|---|---|---|---|
| [0. Cadrer](step-0.md) | Qu'est-ce qui est « suffisant » ? | ouvrir `requirements.yaml` | seuils vides → seuils écrits | `git diff step-0 step-1` |
| [1. Pipeline](step-1.md) | Pourquoi ce script met 30 s ? (91 % : une requête par client ; le CSV ne pèse que 2 %) | `python -m frugal.pipeline` | 30 s → 0,03 s ; 6,1 M → 0,3 M lignes lues | `python -m frugal.pipeline --compare` (slow et fast côte à côte), `frugal.report` |
| [2. Modèle](step-2.md) | Combien de données et de variables faut-il ? | `python -m frugal.model_select` | 79 → 10 variables ; entraînement 2 à 3× plus court ; Gini 0,502 → 0,506 | `MODEL_CARD.md`, `results/model_selection.csv` |
| [3. Garde-fou](step-3.md) | Comment ne pas perdre le gain au prochain commit ? | `pytest -m perf` | aucun contrôle → 9 tests qualité + performance | `FRUGAL_REGRESSION=... pytest -m perf` (rouge) |
| [4a. RAG](step-4.md) | Comment bien interroger un RAG qu'on ne contrôle pas ? | `python -m frugal.rag_eval` | 0 % → 92 % de bonnes réponses ; 882 → 468 tokens/question | `results/rag_grid.csv`, `trace/rag_answers.jsonl` |
| [4b. Agent](step-4.md) | Combien coûte le contexte d'un agent de code ? | `python agent_lab/measure_context.py` | ~27 000 → ~430 tokens par tour | le tableau affiché, `AGENTS.md` |
| [5. Fiche](step-5.md) | Peut-on tout justifier sur une page ? | `python -m frugal.report` | – | `fiche.md` remplie |

(Toutes les commandes se lancent avec `uv run` devant, depuis la racine du projet.)

## Avant de commencer (une seule fois)

```
uv sync
uv run python -m frugal.data_gen --scale 1
```

`data_gen` fabrique les données fictives de toute la démo (clients, crédits, paiements, table de scoring, procédures).
Elles sont synthétiques (aucune donnée réelle) et identiques pour tout le monde (même graine aléatoire), avec des défauts
glissés exprès : doublons, paiements orphelins, revenus manquants, une variable qui triche, deux versions d'une procédure.

> Message `warning: VIRTUAL_ENV=... does not match`: sans gravité, un autre environnement Python est actif dans le
> terminal. Tapez `deactivate` pour le faire disparaître.

## Deux façons de présenter

- **Tout montrer depuis la version finale** (`git checkout main`) : toutes les commandes marchent, on lance « avant » puis « après ».
  C'est le plus simple pour une démo.
- **Construire étape par étape** (`git checkout step-0`, puis `step-1`…) : chaque tag est le point de départ d'une étape ;
  `git diff step-<n> step-<n+1>` montre exactement le code écrit pendant l'étape.

## Les outils transverses

| Commande | À quoi elle sert |
|---|---|
| `uv run python -m frugal.report` | Le tableau de bord : avant / après de chaque étape, lu dans le journal des runs |
| `uv run python -m frugal.trace list` | La liste des runs et qui les a validés |
| `uv run python -m frugal.trace validate <run_id> --by "Prénom Nom, rôle"` | Valider un run (contrôle humain) |
| `trace/runs.jsonl` | Le journal : une ligne par run (données, code, modèle, paramètres, métriques, validation) |
| `requirements.yaml` | Le contrat : seuils de qualité et budgets de ressources lus par le code et les tests |
