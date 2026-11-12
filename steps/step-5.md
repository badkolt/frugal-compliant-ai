# Étape 5 – Remplir la fiche « frugal et conforme » (10 min)

Départ : `git checkout step-5`. Fichier : `fiche.md`.

## En une phrase
On résume toute la démo sur une page : la solution, ses seuils de qualité, son budget de ressources, ses traces et qui a validé,
**avec des chiffres lus dans le journal, jamais de mémoire**.

## Pourquoi cette étape (ce que j'explique)
- Une économie qu'on ne sait pas justifier ne sera ni acceptée par le métier, ni défendable face à un auditeur.
- La fiche répond aux questions que poseront la Conformité, le DPO, un auditeur ou un nouveau collègue :
  à quoi sert la solution, qui décide, qu'est-ce qui est suffisant, combien ça coûte, comment expliquer un résultat.
- Les chiffres viennent du journal des runs (`trace/runs.jsonl`) : chaque nombre de la fiche renvoie à un run précis,
  avec sa version de code et de données.

## Démo pas à pas
1. **Je lance** `uv run python -m frugal.report`.
   **On voit** : pour chaque étape, l'avant / après, les seuils `[OK]` / `[KO]`, et pour chaque run « validated by ».
2. **Je lance** `uv run pytest -m perf` : 13 tests verts (garde-fous pipeline, modèle, RAG, contexte de l'agent).
3. **Je valide** un run devant le public :
   ```
   uv run python -m frugal.trace list
   uv run python -m frugal.trace validate <run_id> --by "Prénom Nom, rôle"
   uv run python -m frugal.report
   ```
   **Je dis** : « un run n'est pas validé tant qu'une personne nommée ne l'a pas dit ; c'est le contrôle humain, tracé ».
4. **On remplit `fiche.md` ensemble**, section par section, en recopiant les chiffres du rapport.

## Résultat attendu
Une fiche remplie, par exemple pour la section 4 (budget de ressources) :

| Étape | Ressource | Avant | Après | Budget | Levier |
|---|---|---|---|---|---|
| 1. Pipeline | temps ; lignes lues | 30 s ; 6,1 M | 0,025 s ; 0,3 M | ≤ 5× la référence ; ≤ 10 % des lignes | Parquet, une requête, filtrer avant joindre |
| 2. Score | variables ; entraînement | 79 ; 1,6 s | 10 ; 0,5 s | ≤ 20 variables ; ≤ 3 s | règle « le plus simple à 1 point de Gini » |
| 4a. Assistant | tokens / question | 882 (0 % ok) | 468 (92 % ok) | ≤ 500 | questions précises, filtres, 3 sources |
| 4b. Agent | tokens de contexte / tour | ~27 000 | ~430 | ≤ 800 | `AGENTS.md` court et versionné |

## Visualiser le gain frugal
- `uv run python -m frugal.report` : le tableau de bord de toute la démo.
- `git log --oneline --decorate` : un commit et un tag par étape.
- `git diff step-0 step-5 --stat` : tout ce qui a été écrit pendant la démo.

## Les trois questions, une dernière fois
Pour chaque étape : quelle ressource a-t-on économisée ? Était-elle vraiment nécessaire ? Qu'a-t-on risqué en échange ?
(À remplir dans la section 5 de la fiche ; les réponses sont à la fin de chaque guide d'étape.)

## À rapporter dans vos propres projets
1. Écrire le seuil avant d'optimiser (`requirements.yaml`).
2. Mesurer avant et après sur le même périmètre ; garder un résultat identique.
3. Choisir le modèle le plus simple dans une tolérance validée par le métier.
4. Protéger le gain par des budgets relatifs et déterministes en CI.
5. Poser des questions précises avec moins de sources ; garder le contexte de l'agent court et versionné.
6. Journaliser chaque run et chaque réponse ; une personne nommée valide.

## Lien AI Act
La fiche, la model card, le journal des runs et le journal des réponses forment ensemble le dossier minimal d'un système
probablement à haut risque : usage prévu, données, performance, contrôle humain, traçabilité.
