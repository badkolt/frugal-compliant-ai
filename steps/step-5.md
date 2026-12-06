# Étape 5 – La fiche « frugal et conforme » (10 min)

> **En une phrase :** on résume toute la démo sur une page : la solution, ses seuils de qualité, son budget de
> ressources, ses traces et qui a validé, **avec des chiffres lus dans le journal, jamais de mémoire**.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## 1. Objectif

- **Une économie qu'on ne sait pas justifier** ne sera ni acceptée par le métier, ni défendable face à un auditeur.
- La fiche répond aux questions que poseront la Conformité, le DPO, un auditeur ou un nouveau collègue : à quoi sert la
  solution, qui décide, qu'est-ce qui est suffisant, combien ça coûte, comment expliquer un résultat.
- Chaque chiffre de la fiche renvoie à **un run précis** du journal, avec sa version de code et de données.

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `fiche.md` | la fiche à remplir, 8 sections |
| `src/frugal/report.py` | le rapport : relit le journal et affiche l'avant / après de chaque étape |
| `src/frugal/trace.py` | le journal des runs et la validation humaine (`list`, `validate`) |
| `trace/runs.jsonl`, `trace/rag_answers.jsonl`, `MODEL_CARD.md` | les preuves |

D'où vient chaque section de la fiche :

| Section de `fiche.md` | Source |
|---|---|
| 1. La solution | `requirements.yaml`, bloc `solution` |
| 2. Composants et lecture AI Act | `requirements.yaml`, bloc `components` (étape 0) |
| 3. Seuils de qualité | `requirements.yaml`, bloc `quality`, et les lignes `[OK]` du rapport |
| 4. Budget de ressources | les lignes `before` / `after` du rapport, et le bloc `budgets` |
| 5. Les trois questions | la section 5 de chaque guide d'étape |
| 6. Traces | `trace/runs.jsonl`, `trace/rag_answers.jsonl`, `MODEL_CARD.md`, `hooks/pre-commit` |
| 7. Validation humaine | `uv run python -m frugal.trace list` |

## 3. Pas à pas

### 3.1 Vérifier que tout est à jour

Le rapport prend le dernier run de chaque étape. Pour que tous les chiffres viennent du même code, relancez une fois les
étapes dans l'ordre :

```bash
uv run python -m frugal.pipeline --version slow
```

```bash
uv run python -m frugal.pipeline --version fast
```

```bash
uv run python -m frugal.model_select --baseline
```

```bash
uv run python -m frugal.model_select
```

```bash
uv run python -m frugal.rag_eval
```

```bash
uv run python agent_lab/measure_context.py
```

Puis le garde-fou complet (pipeline, modèle, RAG, contexte de l'agent) :

```bash
uv run pytest -m perf
```

```
13 passed
```

### 3.2 Lire le rapport complet

```bash
uv run python -m frugal.report
```

**À lire :** l'en-tête donne la `data_version` actuelle ; chaque bloc donne l'avant / après, les `[OK]` / `[KO]`,
la version du code et des données, et qui a validé. Le mode de lecture est détaillé dans le
[README, section 3](../README.md#3-valider-et-comprendre-le-rapport).

### 3.3 Valider les runs devant le public

```bash
uv run python -m frugal.trace list
```

```
step2_model-20261112T182600671716             not validated
step1_pipeline-20261112T183151673804          not validated
```

Vos identifiants seront différents : copiez celui du `step2_model` affiché par la commande précédente.

```bash
uv run python -m frugal.trace validate <run_id du step2_model> --by "Prénom Nom, rôle"
```

Relancez `uv run python -m frugal.report` : la ligne `validated by` affiche le nom.

**À dire :** « un run n'est pas validé tant qu'une personne nommée ne l'a pas dit ; c'est le contrôle humain, et il est
tracé ».

### 3.4 Retrouver une validation en SQL

```bash
uv run python -m frugal.sql "SELECT run_id, step, code_version, validated_by FROM runs ORDER BY timestamp DESC LIMIT 5"
```

**À lire :** la validation est une ligne du journal (`step = validation`) : on sait qui a validé quel run, et quand.

### 3.5 Remplir `fiche.md` ensemble

Section par section, en recopiant les chiffres du rapport. Exemple pour la section 4 (budget de ressources) :

| Étape | Ressource | Avant | Après | Budget | Levier |
|---|---|---|---|---|---|
| 1. Pipeline | temps ; lignes lues | 25 s ; 6,1 M | 0,03 s ; 0,3 M | ≤ 5× la référence ; ≤ 10 % des lignes | une requête, Parquet, filtrer avant de joindre |
| 2. Score | variables ; entraînement | 79 ; 1,6 s | 10 ; 0,5 s | ≤ 20 variables ; ≤ 3 s | le plus simple à 1 point de Gini |
| 4a. Assistant | tokens / question | 882 (0 % ok) | 468 (92 % ok) | ≤ 500 | questions précises, filtres, 3 sources |
| 4b. Agent | tokens de contexte / tour | ~33 000 | ~430 | ≤ 800 | `AGENTS.md` court et versionné |

## 4. Valider dans le rapport

La fiche est complète quand :

| Vérification | Où |
|---|---|
| tous les blocs du rapport sont remplis, avec la même `code` et la même `data` | `uv run python -m frugal.report` |
| toutes les lignes de seuil sont `[OK]` | idem |
| le garde-fou est vert | `uv run pytest -m perf` → `13 passed` |
| au moins le run du score est validé par une personne nommée | `validated by:` dans le rapport |
| chaque chiffre de `fiche.md` se retrouve dans le rapport | relecture croisée |

## 5. La plus-value frugale, sur toute la démo

Le détail, levier par levier, est dans la [synthèse](synthese.md).

| Étape | Ressource économisée | Était-elle nécessaire ? | Risque, et sa parade |
|---|---|---|---|
| 1. Pipeline | temps ×1 000, données lues ÷ 20 | non : 17 milliards de lignes parcourues pour 3 000 clients | changer une règle métier → comparaison à une référence |
| 2. Modèle | 69 variables, entraînement ÷ 3 | non : le Gini plafonne à 10 variables | sous-apprendre un segment → test hors période, seuil de Gini |
| 3. Garde-fou | les régressions futures | oui : sans test, le gain ne survit pas | tests instables → budgets relatifs et déterministes |
| 4a. RAG | tokens par bonne réponse ÷ 2,6 | non : les sources 4 à 6 n'étaient jamais lues | rater un document → seuil de taux de succès testé |
| 4b. Agent | tokens de contexte ÷ 80 | non : historique et code recopié ne sont pas des instructions | oublier une règle → test de couverture |

**À rapporter dans vos propres projets :**

1. Écrire le seuil avant d'optimiser (`requirements.yaml`).
2. Mesurer avant et après sur le même périmètre ; garder un résultat identique.
3. Choisir le modèle le plus simple dans une tolérance validée par le métier.
4. Protéger le gain par des budgets relatifs et déterministes, testés à chaque commit (hook) ou en CI.
5. Poser des questions précises avec moins de sources ; garder le contexte de l'agent court et versionné.
6. Journaliser chaque run et chaque réponse ; une personne nommée valide.

**Lien AI Act :** la fiche, la model card, le journal des runs et le journal des réponses forment ensemble le dossier
minimal d'un système probablement à haut risque : usage prévu, données, performance, contrôle humain, traçabilité.

---

**Étape précédente :** [Synthèse des leviers frugaux](synthese.md) · **Retour :** [README](../README.md)
