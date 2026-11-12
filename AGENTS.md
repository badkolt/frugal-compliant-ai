# AGENTS.md – contexte pour les agents de code (à garder court : il est envoyé à chaque tour)

Aide aux conseillers Acme Crédit : score de risque de défaut (`src/frugal/model_select.py`) + assistant
procédures évalué comme un RAG boîte noire (`src/frugal/rag_eval.py`). Données synthétiques ; rien ne quitte la machine.

## Commandes (Windows, WSL, Linux, macOS)
- Tout lancer avec `uv run` depuis la racine, par ex. `uv run python -m frugal.pipeline`.
- Avant de commiter : `uv run pytest -m perf` (garde-fou qualité + performance). Ne jamais désactiver un test qui échoue.
- Aucune nouvelle dépendance sans l'accord de l'équipe.

## Règles que le code doit respecter
- Seuils et budgets dans `requirements.yaml` ; les lire avec `frugal.config.get`, jamais en dur.
- Résumé des retards (`src/frugal/pipeline.py`) : retard = max(0, (paid_date ou REF_DATE) - due_date),
  REF_DATE = 2025-12-31, échéances après REF_DATE exclues, paiements orphelins écartés,
  une ligne par customer_id (le `created_at` le plus récent gagne). La sortie doit égaler `reference_summary`.
- Score : entraînement mois 1-19, test hors période (out-of-time) mois 20-24. Ne jamais utiliser
  `collections_flag_days` (connue seulement après le défaut). Garder la règle : le modèle le plus simple à
  1 point de Gini du meilleur. Relancer `uv run python -m frugal.model_select` pour régénérer `MODEL_CARD.md`.
- Traces : journaliser chaque run avec `frugal.trace.log_run` (champs dans `requirements.yaml`) ; les réponses
  de l'assistant vont dans `trace/rag_answers.jsonl` avec question, sources et versions des documents.

## Style
Petites fonctions, code et commentaires en anglais, annotations de type, un changement par commit.
