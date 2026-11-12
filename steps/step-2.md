# Étape 2 – Choisir le modèle ML selon le coût et la qualité (30 min)

Départ : `git checkout step-2`. Code : `src/frugal/model_select.py`.

## En une phrase
On remplace un modèle « tout, partout » (80 variables, Gini trompeur de 0,91) par **le modèle le plus simple qui atteint
la qualité requise** : 10 variables, Gini honnête de 0,506, entraînement 2 à 3× plus court.

## Pourquoi cette étape (ce que j'explique)
- Le réflexe courant : toutes les données, toutes les variables, le modèle le plus puissant. Ça coûte en calcul, mais
  surtout **chaque variable doit être collectée, gouvernée, surveillée et expliquée** au conseiller.
- Avant de réduire, il faut une évaluation **honnête** : sinon on optimise un chiffre faux. Deux pièges classiques :
  une variable qui « triche » (fuite) et un découpage aléatoire alors qu'en production on prédit le futur.
- Règle de décision écrite dans `requirements.yaml` : **le modèle le plus simple à 1 point de Gini du meilleur**.
  Ce n'est pas le data scientist seul qui fixe cette tolérance : c'est une décision métier.

## Point de départ
Au tag `step-2`, `model_select.py` ne sait faire que `--baseline` : gradient boosting, toutes les lignes, les 80 variables,
découpage aléatoire. La sélection honnête est écrite pendant l'étape (complète au tag `step-3`).

## Démo pas à pas
1. **Je lance** `uv run python -m frugal.model_select --baseline` (≈ 20 s).
   **On voit** : `baseline hgb, 240,000 rows x 80 features, random split: gini=0.913`.
   **Je dis** : « 0,91 pour un score de crédit, c'est trop beau pour être vrai. Le mettriez-vous en production ? »
2. **Je lance** `uv run python -m frugal.model_select` (≈ 30 s) et je commente chaque bloc affiché :
   1. **Détection de fuite** : `collections_flag_days` a une AUC de 0,98 à elle seule. C'est le nombre de jours en
      recouvrement : on ne le connaît **qu'après** le défaut. Elle est exclue.
   2. **Découpage hors période** : entraînement sur les mois 1 à 19, test sur les mois 20 à 24, comme en production.
      Avec la fuite : 0,612 ; sans la fuite : **0,502**. C'est la vraie référence.
   3. **Grille lignes × variables** : deux tableaux (régression logistique et gradient boosting), Gini et temps
      d'entraînement pour 5k / 20k / 50k / toutes les lignes et 5 / 10 / 15 / 20 / 40 / 79 variables.
      **Je dis** : « regardez les colonnes : au-delà de 10 variables, le Gini ne monte plus ».
   4. **Choix** :
      ```
      Reference: oot_all_rows_all_features  hgb  gini=0.502 fit=1.6s (79 features)
      Chosen   : rows_all_feat_10           hgb  gini=0.506 fit=0.5s <- simplest within 1 Gini point of the best
      Cheapest within 2 points: rows_20000_feat_10 logreg gini=0.488 fit=0.016s
      Chosen vs reference: 69 fewer features, 3.0x less fit time, +0.4 Gini point
      ```
3. **J'ouvre** `MODEL_CARD.md` : générée automatiquement à partir du run (usage prévu, données, variables, performance,
   règle de choix, limites, validation).

## Prédire (question au public)
Le modèle de départ a un Gini de 0,91. Quel Gini attendez-vous une fois la fuite retirée et le test fait sur des mois futurs ?
Combien de variables faut-il vraiment ?

## Résultat attendu
| | Départ | Référence honnête | Retenu |
|---|---|---|---|
| Découpage | aléatoire | hors période | hors période |
| Variables | 80 (dont la fuite) | 79 | **10** |
| Gini | 0,913 (faux) | 0,502 | **0,506** |
| Temps d'entraînement | ~2 s | ~1,6 s | **~0,5 s** |
| Données en mémoire | – | 77 Mo | **11 Mo** |

## Visualiser le gain frugal
- **La grille complète** : `results/model_selection.csv` (une ligne par configuration testée, à ouvrir dans un tableur
  pour tracer Gini et temps en fonction du nombre de variables).
- **La documentation** : `MODEL_CARD.md` (tableau « Retenu » vs « Référence »).
- **Les chiffres** : `uv run python -m frugal.report` (section 2).
- **Le code écrit pendant l'étape** : `git diff step-2 step-3 -- src/frugal/model_select.py`.

## À vous (5 min)
Passez `elbow_tolerance_gini` à `0.02` dans `requirements.yaml` et relancez `uv run python -m frugal.model_select`.
Quel modèle est retenu ? Combien de temps d'entraînement économise-t-il, pour combien de points de Gini ? Qui doit décider ?

<details><summary>Réponse attendue</summary>

Une régression logistique, 20 000 lignes, 10 variables : Gini 0,488, entraînement ~0,02 s, soit environ 30× moins cher que le
boosting retenu pour 1,8 point de Gini en moins. Plus simple à expliquer au conseiller. La tolérance est une décision métier
et risques : combien vaut un point de Gini en pertes évitées ? Remettez ensuite `0.01`.
</details>

## Les trois questions
- Ressource économisée : temps d'entraînement, mémoire, données, et surtout 69 variables à collecter, gouverner et surveiller.
- Était-elle nécessaire ? Non : au-delà d'environ 10 variables le Gini ne progresse plus.
- Risque : sous-apprendre un segment de clientèle. Parades : test hors période, seuil minimal de Gini, suivi de la dérive.

## Lien AI Act
Un score de crédit est probablement à haut risque. Le run est journalisé (données, code, variables, métriques), la
`MODEL_CARD.md` est générée à partir du run, et une personne nommée valide :
```
uv run python -m frugal.trace validate <run_id> --by "Prénom Nom, rôle"
```
