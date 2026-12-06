# Fiche « frugal et conforme » – aide aux conseillers Acme Crédit

> Remplie ensemble à l'étape 5. Les chiffres viennent de `uv run python -m frugal.report` (le journal des runs),
> jamais de mémoire. Les seuils et budgets viennent de `requirements.yaml`.
> Ceci n'est pas un avis juridique : la lecture AI Act est celle des ingénieurs et doit être confirmée par la Conformité et le DPO.

## 1. La solution
| | |
|---|---|
| Finalité | |
| Utilisateurs | |
| Qui décide | Le conseiller garde la décision finale. Comment peut-il passer outre ? |
| Données | Synthétiques (version des données : `...`) |
| Responsable | |

## 2. Composants et lecture AI Act
| Composant | Type | Lecture d'ingénieur | Ce que cela implique pour nous |
|---|---|---|---|
| Score de risque de défaut | ML classique | probablement à haut risque | |
| Assistant procédures | RAG (boîte noire) | surtout transparence | |
| Agent de code | outil de développement | | |

## 3. Seuils de qualité (qualité minimale acceptable)
| Composant | Métrique | Seuil | Mesuré | OK ? |
|---|---|---|---|---|
| Pipeline | identique à la référence | écart max 1e-9 | | |
| Score | Gini hors période | | | |
| Score | Brier | | | |
| Assistant | taux de succès / faits clés | | | |
| Contexte de l'agent | couverture des faits | | | |

## 4. Budget de ressources (ce qu'on accepte de dépenser)
| Étape | Ressource (indicateur) | Avant | Après | Budget | Levier |
|---|---|---|---|---|---|
| 1. Pipeline | temps, lignes lues | | | | |
| 2. Score | temps d'entraînement, variables | | | | |
| 4a. Assistant | tokens de prompt / question | | | | |
| 4b. Agent de code | tokens de contexte / semaine | | | | |

Énergie : non mesurée (pas d'accès au matériel de production). On raisonne : moins de temps et
moins de tokens sur le même matériel, c'est moins d'énergie.

## 5. Les trois questions, par étape
| Étape | Quelle ressource a-t-on économisée ? | Était-elle vraiment nécessaire ? | Qu'a-t-on risqué en échange ? |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4a | | | |
| 4b | | | |

## 6. Traces (pour expliquer un résultat après coup)
| Quoi | Où | Champs |
|---|---|---|
| Chaque run | `trace/runs.jsonl` | |
| Chaque réponse de l'assistant | `trace/rag_answers.jsonl` | |
| Le modèle | `MODEL_CARD.md` | |
| Le garde-fou | hook `hooks/pre-commit` (et job de CI `perf-guard` si une CI existe) | |

## 7. Validation humaine
| Run | Validé par (nom, rôle) | Date |
|---|---|---|
| | | |

## 8. Points ouverts et prochaine étape
- 
- 
