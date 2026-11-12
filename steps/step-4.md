# Étape 4 – Optimiser le contexte d'un RAG et d'un agent de code (35 min)

Départ : `git checkout step-4`.

Les deux parties parlent de la même chose : **avec un LLM, la ressource principale est le contexte** (les tokens envoyés).
On ne change ni le modèle ni le moteur : on change **ce qu'on lui envoie**.

---

## 4a. L'assistant des conseillers (RAG, 20 min) – `src/frugal/rag_eval.py`

### En une phrase
En posant des questions précises, filtrées, avec moins de sources, l'assistant passe de **0 % à 92 % de bonnes réponses**
tout en consommant **deux fois moins de tokens**.

### Pourquoi cette étape (ce que j'explique)
- Un RAG retrouve des passages de documents (les « sources ») et les donne à un LLM qui rédige la réponse. Chaque source
  envoyée coûte des tokens, de la latence et de l'énergie.
- Le moteur est géré par une autre équipe : on le traite comme une **boîte noire**. Le seul levier qui reste, c'est
  **la façon de demander**, et c'est un levier puissant.
- On évalue sur 12 questions de référence dont on connaît le bon document et les faits clés. Pour chaque réponse, un
  diagnostic dit **où** ça casse :
  - `retrieval` : le bon document n'est pas dans les sources → reformuler avec le vocabulaire des documents ;
  - `generation` : le document est là mais pas le fait → moins de sources, ou une question plus étroite ;
  - `ok` : bon document et tous les faits clés.

### Point de départ
Les conseillers posent des questions courtes et vagues (« Combien coûte un remboursement anticipé ? »), et l'assistant
renvoie 6 sources par défaut.

### Démo pas à pas
1. **Je lance** (facultatif, pour montrer le serveur) `uv run python -m frugal.blackbox_rag` dans un second terminal.
   Sinon `rag_eval` le démarre tout seul.
2. **Je lance** `uv run python -m frugal.rag_eval --formulation vague`.
   **On voit** : une colonne de diagnostics, aucun `ok`, ~880 tokens par question.
   **Je dis** : « avec les questions telles qu'on les pose aujourd'hui, l'assistant ne donne aucune réponse complète ».
3. **Je lance** `uv run python -m frugal.rag_eval` (toutes les formulations).
   **On voit** : un tableau question × formulation, puis le résumé :
   ```
                           hit_rate  key_facts    ok  prompt_tokens_mean  tokens_per_ok
   vague                        0.5       0.00  0.00              882            NaN
   precise                      1.0       0.88  0.83             1098           1318
   precise_filter               1.0       0.96  0.92              952           1038
   precise_filter_small_k       1.0       0.96  0.92              468            510
   ```
   puis la vérification des seuils de `requirements.yaml` (`[OK] ...`).
   **Je dis** :
   - « question précise : le bon document est toujours trouvé (hit_rate 1,0) » ;
   - « filtre par date : on écarte l'ancienne version d'une procédure (Q01) » ;
   - « 3 sources au lieu de 6 : même qualité, moitié moins de tokens. Les sources 4 à 6 n'étaient jamais utilisées ».
4. **Je montre** la question qui échoue toujours (Q02) : la réponse est coupée entre deux passages du document.
   **Je dis** : « aucune formulation ne la corrige : c'est un problème du moteur, à remonter à l'équipe qui le gère ».

### Prédire (question au public)
Sur 12 questions vagues, combien obtiennent une bonne réponse ? Et si on envoie 2 fois moins de sources, la qualité baisse-t-elle ?

### Résultat attendu
| Formulation | Bon document trouvé | Réponses complètes | Tokens / question | Tokens par bonne réponse |
|---|---|---|---|---|
| Vague (aujourd'hui) | 50 % | 0 % | 882 | – |
| Précise | 100 % | 83 % | 1 099 | 1 318 |
| Précise + filtre | 100 % | 92 % | 952 | 1 038 |
| **Précise + filtre + 3 sources** | **100 %** | **92 %** | **468** | **510** |

### Visualiser le gain frugal
- **Le détail par question** : `results/rag_grid.csv` (diagnostic, tokens, sources de chaque essai).
- **La trace de chaque réponse** : `trace/rag_answers.jsonl` (question, filtres, sources, versions des documents, réponse, tokens).
- **Les chiffres** : `uv run python -m frugal.report` (section 4a, colonne « tokens per ok answer »).
- **Le garde-fou** (tag `step-5`) : `FRUGAL_REGRESSION=top_k uv run pytest -m perf` → échec, 1 312 tokens par question pour
  la même qualité.

### À vous (5 min)
À partir de `results/rag_grid.csv`, écrivez **5 règles pour interroger cet assistant**.
Quelle question échoue avec toutes les formulations, et pourquoi aucune reformulation ne peut la corriger ?

<details><summary>Réponse attendue</summary>

1. Utiliser le vocabulaire des documents (« privation d'emploi », pas « perdu mon travail »).
2. Un fait par question.
3. Filtrer par date ou type de document quand plusieurs versions coexistent ; vérifier la date `updated` des sources.
4. Demander peu de sources (3) : même réponse, moitié moins de tokens.
5. Toujours lire les sources : pas de bon document → reformuler ; bon document sans le fait → question plus étroite ou signalement.

Q02 échoue toujours : la phrase clé est coupée entre deux passages (découpage sans recouvrement). C'est au moteur de corriger.
</details>

### Les trois questions
- Ressource économisée : tokens par réponse utile (÷ 2,6 entre « précise » et « précise + filtre + 3 sources »), et latence.
- Était-elle nécessaire ? Non : les sources 4 à 6 n'étaient jamais lues par le générateur.
- Risque : trop peu de sources ratent un document. Parade : le seuil de taux de succès (≥ 90 %) testé automatiquement.

### Lien AI Act
Chaque réponse est journalisée avec ses sources et la version des documents : on peut expliquer une réponse après coup
(« pourquoi l'assistant a-t-il donné l'ancienne indemnité ? »).

---

## 4b. L'agent de code (15 min) – `agent_lab/`

### En une phrase
Un fichier de contexte **court et versionné** (`AGENTS.md`, ~430 tokens) dit tout ce dont l'agent a besoin, là où coller le
dépôt coûte **~27 000 tokens à chaque tour**.

### Pourquoi cette étape (ce que j'explique)
- Un agent de code (Claude Code, Copilot, etc.) relit son fichier de contexte **à chaque tour de chaque conversation**.
  Un token de trop dans ce fichier est payé des centaines de fois par semaine.
- Plus long ne veut pas dire mieux : un long fichier « sympathique » est souvent **périmé** et oublie les règles importantes.
- On mesure deux choses : la taille (tokens) et la **couverture** : le fichier contient-il les faits dont chaque tâche a
  besoin (`agent_lab/tasks.yaml`) ? Par exemple : ne jamais utiliser la variable qui fuit, où sont les seuils, comment lancer
  le garde-fou.

### Point de départ
Au tag `step-4`, deux habitudes existent : « tout coller » (README + tout le code) et un long fichier écrit à la main
(`agent_lab/contexts/B_long_handwritten.md`). Pas encore d'`AGENTS.md`.

### Démo pas à pas
1. **Je lance** `uv run python agent_lab/measure_context.py`.
   **On voit** (version finale) :
   ```
                       tokens   T1   T2   T3 coverage tokens_per_week  within_budget
   A_paste_everything   27356 100% 100% 100%     100%      24,620,400          False
   B_long_handwritten    1799  67%  29%  50%      29%       1,619,100          False
   AGENTS.md              426 100% 100% 100%     100%         383,400           True
   ```
   puis la liste des règles que le long fichier **ne dit pas**.
   **Je dis** :
   - « tout coller : complet, mais 25 millions de tokens par semaine pour 6 développeurs » ;
   - « le long fichier : 4 fois plus cher que `AGENTS.md`, et il oublie la variable interdite et les traces » ;
   - « `AGENTS.md` : 23 lignes, tout ce qu'il faut, sous le budget ».
2. **J'ouvre** `AGENTS.md` : commandes, règles métier, règles de trace, style. Que des faits, pas d'historique ni de politesse.

### Prédire (question au public)
Coller tout le dépôt « pour que l'agent sache tout » : combien de tokens par semaine pour une équipe de 6 personnes ?

### Résultat attendu
| Variante | Tokens par tour | Couverture des tâches | Tokens par semaine (6 devs × 15 conversations × 10 tours) |
|---|---|---|---|
| Tout coller | ~27 000 | 100 % | ~25 M |
| Long fichier écrit à la main | ~1 800 | 29 % | ~1,6 M |
| **`AGENTS.md`** | **~430** | **100 %** | **~0,4 M** |

### Visualiser le gain frugal
- Le tableau affiché par `measure_context.py` (et la section 4b de `uv run python -m frugal.report`).
- Le fichier écrit pendant l'étape : `git diff step-4 step-5 -- AGENTS.md`.
- Le garde-fou (tag `step-5`) : `tests/test_agent_context.py` échoue si `AGENTS.md` dépasse 800 tokens ou oublie un fait.

### À vous (5 min)
Écrivez `AGENTS.md` à la racine : court, factuel, versionné avec le code. Mesurez-le
(`uv run python agent_lab/measure_context.py`) : sous 800 tokens ? Toutes les tâches couvertes ?

<details><summary>Réponse attendue</summary>

Voir `AGENTS.md` au tag `step-5` : commandes (`uv run`, `pytest -m perf`), pas de nouvelle dépendance, seuils dans
`requirements.yaml`, règles du pipeline, découpage hors période, variable interdite, régénération de la model card, traces.
Le cache de prompt réduit le prix d'un contexte répété, mais pas la place qu'il occupe ni son obsolescence.
</details>

### Les trois questions
- Ressource économisée : tokens de contexte, envoyés des centaines de fois par semaine.
- Était-elle nécessaire ? Non : l'historique, la politesse et le code recopié ne sont pas des instructions.
- Risque : un fichier trop court oublie une règle. Parade : le test de couverture.

### Lien AI Act
Le fichier de contexte est relu et versionné comme du code ; le code produit par l'agent passe par le même garde-fou que le reste.
