# Étape 4 – Optimiser le contexte d'un RAG et d'un agent de code (35 min)

> **En une phrase :** avec un LLM, la ressource principale est **le contexte**, c'est-à-dire les tokens envoyés. Sans
> changer ni le modèle ni le moteur, on change **ce qu'on lui envoie** : l'assistant passe de 0 % à 92 % de bonnes
> réponses avec deux fois moins de tokens, et l'agent de code passe de 33 000 à 430 tokens par tour.

L'étape a deux parties : **4a. l'assistant des conseillers (RAG)**, puis **4b. l'agent de code**.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

# 4a. L'assistant des conseillers (RAG, 20 min)

## 1. Objectif

- Un RAG retrouve des passages de documents (les « sources ») et les donne à un LLM qui rédige la réponse. **Chaque
  source envoyée coûte des tokens**, de la latence et de l'énergie.
- Le moteur est géré par une autre équipe : on le traite comme une **boîte noire**. Le seul levier qui reste est
  **la façon de demander**, et c'est un levier puissant.
- On évalue sur 12 questions de référence dont on connaît le bon document et les faits clés. Un diagnostic dit **où**
  ça casse :

| Diagnostic | Signification | Remède |
|---|---|---|
| `retrieval` | le bon document n'est pas dans les sources | reformuler avec le vocabulaire des documents |
| `generation` | le document est là, mais pas le fait dans la réponse | moins de sources, ou une question plus étroite |
| `ok` | bon document et tous les faits clés | – |

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `src/frugal/blackbox_rag.py` | le serveur RAG « boîte noire » (TF-IDF, 6 sources par défaut) |
| `src/frugal/rag_eval.py` | l'évaluation : 12 questions × 4 formulations |
| `data/rag_docs/golden_questions.json` | les questions de référence, le bon document et les faits clés attendus |
| `results/rag_grid.csv` | le résultat de chaque essai |
| `trace/rag_answers.jsonl` | chaque réponse : question, filtres, sources, versions des documents, tokens |

Une question de référence :

```json
{
  "qid": "Q01",
  "question_vague": "Combien coûte un remboursement anticipé ?",
  "question_precise": "Quelle est l'indemnité de remboursement anticipé en vigueur depuis 2025 pour solder un crédit ?",
  "filters": {"updated_after": "2025-01-01"},
  "expected_doc_ids": ["PROC-REMB-ANTICIPE-2025"],
  "key_facts": ["0,5 %", "150 €"]
}
```

Les quatre formulations testées, et le diagnostic (extrait de `rag_eval.py`) :

```python
def query_for(q, formulation, small_k):          # renvoie (question, filtres, nombre de sources)
    if formulation == "vague":           return q["question_vague"], {}, None           # comme aujourd'hui
    if formulation == "precise":         return q["question_precise"], {}, None         # vocabulaire des documents
    if formulation == "precise_filter":  return q["question_precise"], q["filters"], None   # + filtre de date
    return q["question_precise"], q["filters"], small_k                                 # + 3 sources au lieu de 6

def diagnose(hit, facts_found):
    if not hit:
        return "retrieval"
    return "ok" if facts_found == 1 else "generation"
```

## 3. Pas à pas

### 3.1 Les questions telles qu'on les pose aujourd'hui

Question au public : « sur 12 questions vagues, combien obtiennent une bonne réponse ? »

```bash
uv run python -m frugal.rag_eval --formulation vague
```

```
             hit_rate  key_facts   ok  prompt_tokens_mean  prompt_tokens_max
vague             0.5        0.0  0.0              882.42               1784

[KO] vague: hit_rate = 0.50 (requirement >= 0.9)
[KO] vague: key_facts = 0.00 (requirement >= 0.9)
[KO] vague: prompt_tokens_mean = 882.42 (requirement <= 500)
```

**À lire :** le bon document n'est trouvé qu'une fois sur deux, et **aucune** réponse n'est complète, pour 882 tokens
par question. (Le serveur RAG démarre tout seul ; pour le voir tourner, lancez
`uv run python -m frugal.blackbox_rag` dans un autre terminal avant.)

### 3.2 Toutes les formulations

```bash
uv run python -m frugal.rag_eval
```

```
                        hit_rate  key_facts    ok  prompt_tokens_mean  prompt_tokens_max  tokens_per_ok
vague                        0.5       0.00  0.00              882.42               1784            NaN
precise                      1.0       0.88  0.83             1098.50               1802         1318.0
precise_filter               1.0       0.96  0.92              951.50               1330         1038.0
precise_filter_small_k       1.0       0.96  0.92              467.75                728          510.0

[OK] precise_filter_small_k: hit_rate = 1.00 (requirement >= 0.9)
[OK] precise_filter_small_k: key_facts = 0.96 (requirement >= 0.9)
[OK] precise_filter_small_k: prompt_tokens_mean = 467.75 (requirement <= 500)
[OK] precise_filter_small_k: prompt_tokens_max = 728.00 (requirement <= 800)
```

**À lire, ligne par ligne :**
- `precise` : avec le vocabulaire des documents, le bon document est toujours trouvé (`hit_rate` 1,0) ;
- `precise_filter` : le filtre de date écarte l'ancienne version d'une procédure ;
- `precise_filter_small_k` : 3 sources au lieu de 6, **même qualité, moitié moins de tokens**. Les sources 4 à 6
  n'étaient jamais utilisées ;
- `tokens_per_ok` : le coût d'une réponse **utile**, la vraie mesure frugale (1 318 → 510).

Lancez toujours cette commande complète en dernier : le rapport lit le dernier run.

### 3.3 Le détail par question, en SQL

```bash
uv run python -m frugal.sql "SELECT qid, formulation, diagnosis, prompt_tokens, sources FROM rag_grid WHERE qid IN ('Q01', 'Q02') ORDER BY qid, formulation"
```

```
qid            formulation  diagnosis  prompt_tokens  sources
Q01                precise generation           1094  PROC-REMB-ANTICIPE-2021 PROC-REMB-ANTICIPE-2025 PROC-CESSION-VEHICULE ...
Q01         precise_filter         ok            178  PROC-REMB-ANTICIPE-2025
Q01                  vague generation           1012  PROC-REMB-ANTICIPE-2021 PROC-REMB-ANTICIPE-2025 PROC-ECHEANCIER ...
Q02 precise_filter_small_k generation            705  PROC-SURENDETTEMENT PROC-RETRACTATION PROC-CHANGEMENT-RIB
```

**À lire :**
- **Q01** : sans filtre, la procédure de 2021 et celle de 2025 arrivent ensemble et la réponse mélange les deux tarifs.
  Avec le filtre de date, une seule source, la bonne, et 178 tokens au lieu de 1 094.
- **Q02** échoue avec toutes les formulations : la phrase clé est coupée entre deux passages du document. Aucune
  reformulation ne la corrige : c'est un problème du moteur, à remonter à l'équipe qui le gère.

### 3.4 Expliquer une réponse après coup (AI Act)

« Pourquoi l'assistant a-t-il donné ce tarif ? » Le journal des réponses permet de le dire :

```bash
uv run python -m frugal.sql "SELECT timestamp, question, filters, sources, answer FROM rag_answers WHERE qid = 'Q01' AND top_k = 3 ORDER BY timestamp DESC LIMIT 1"
```

```
question : Quelle est l'indemnité de remboursement anticipé en vigueur depuis 2025 pour solder un crédit ?
filters  : {"updated_after": "2025-01-01"}
sources  : ["PROC-REMB-ANTICIPE-2025#0"]
answer   : ... Depuis février 2025, l'indemnité est de 0,5 % du capital remboursé, plafonnée à 150 € ...
```

**À lire :** la question, le filtre, la source exacte (et sa version, dans `document_versions`) et la réponse : tout ce
qu'il faut pour expliquer la réponse à un conseiller ou à un auditeur.

## 4. Valider dans le rapport

```bash
uv run python -m frugal.report
```

```
4a. Adviser assistant (RAG)
  vague                    hit 0.50 | facts 0.00 | 882 prompt tokens/question | tokens per ok answer None
  precise                  hit 1.00 | facts 0.88 | 1098 prompt tokens/question | tokens per ok answer 1318.0
  precise_filter           hit 1.00 | facts 0.96 | 952 prompt tokens/question | tokens per ok answer 1038.0
  precise_filter_small_k   hit 1.00 | facts 0.96 | 468 prompt tokens/question | tokens per ok answer 510.0
```

| Ce qu'on lit | C'est validé si… |
|---|---|
| `hit` de la dernière ligne | ≥ 0,9 (`quality.rag.min_hit_rate`) |
| `facts` de la dernière ligne | ≥ 0,9 (`quality.rag.min_key_facts_found`) |
| `prompt tokens/question` de la dernière ligne | ≤ 500 (`budgets.rag.max_prompt_tokens_mean`) |
| `tokens per ok answer` | il baisse de ligne en ligne : chaque réponse utile coûte moins cher |
| les 4 lignes présentes | sinon relancez `uv run python -m frugal.rag_eval` sans option |

Le garde-fou de l'étape 3 couvre aussi le RAG. Simulez un collègue qui pense que « plus de contexte ne peut pas nuire » :

```bash
FRUGAL_REGRESSION=top_k uv run pytest -m perf
```

```
FAILED tests/test_rag_guard.py::test_rag_token_budget - AssertionError: 1312 prompt tokens per question on average
```

Même qualité, mais 1 312 tokens par question au lieu de 468 : le test le refuse.

## 5. La plus-value frugale

| Formulation | Bon document trouvé | Réponses complètes | Tokens / question | Tokens par bonne réponse |
|---|---|---|---|---|
| Vague (aujourd'hui) | 50 % | 0 % | 882 | – |
| Précise | 100 % | 83 % | 1 099 | 1 318 |
| Précise + filtre | 100 % | 92 % | 952 | 1 038 |
| **Précise + filtre + 3 sources** | **100 %** | **92 %** | **468** | **510** |

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Les tokens par réponse utile (÷ 2,6 entre « précise » et « précise + filtre + 3 sources »), et la latence. |
| Était-elle vraiment nécessaire ? | Non : les sources 4 à 6 n'étaient jamais lues par le générateur. |
| Qu'a-t-on risqué ? | Trop peu de sources ratent un document. Parade : le seuil de taux de succès (≥ 90 %), testé automatiquement. |

**Lien AI Act :** chaque réponse est journalisée avec ses sources et la version des documents ; on peut expliquer une
réponse après coup.

## 6. À vous (5 min)

À partir de `results/rag_grid.csv`, écrivez **5 règles pour interroger cet assistant**.

<details><summary>Réponse attendue</summary>

1. Utiliser le vocabulaire des documents (« privation d'emploi », pas « perdu mon travail »).
2. Un fait par question.
3. Filtrer par date ou type de document quand plusieurs versions coexistent ; vérifier la date des sources.
4. Demander peu de sources (3) : même réponse, moitié moins de tokens.
5. Toujours lire les sources : pas de bon document → reformuler ; bon document sans le fait → question plus étroite ou signalement.
</details>

---

# 4b. L'agent de code (15 min)

## 1. Objectif

- Un agent de code (Claude Code, Copilot, etc.) relit son fichier de contexte **à chaque tour de chaque conversation**.
  Un token de trop dans ce fichier est payé des centaines de fois par semaine.
- **Plus long ne veut pas dire mieux** : un long fichier « sympathique » est souvent périmé et oublie les règles importantes.
- On mesure deux choses : la **taille** (tokens) et la **couverture** : le fichier dit-il les faits dont chaque tâche a
  besoin ? Par exemple : ne jamais utiliser la variable qui fuit, où sont les seuils, comment lancer le garde-fou.

## 2. Le code concerné

| Fichier | Rôle |
|---|---|
| `agent_lab/tasks.yaml` | 3 tâches de code réalistes, les faits du projet dont chacune a besoin, et l'usage de l'équipe |
| `agent_lab/contexts/B_long_handwritten.md` | l'habitude « long fichier écrit à la main » |
| `AGENTS.md` | le fichier de contexte court et versionné (23 lignes) |
| `agent_lab/measure_context.py` | la mesure : tokens, couverture, tokens par semaine |

Extrait de `agent_lab/tasks.yaml` : un fait, et l'hypothèse d'usage.

```yaml
usage:
  developers: 6
  conversations_per_dev_per_week: 15
  turns_per_conversation: 10    # le fichier de contexte est renvoyé à chaque tour

facts:
  leak: {say: "ne jamais utiliser collections_flag_days (connue seulement après le défaut)",
         patterns: ["collections_flag_days"]}       # « couvert » si le motif apparaît dans le fichier
```

Tokens par semaine = tokens du fichier × 6 développeurs × 15 conversations × 10 tours.

## 3. Pas à pas

### 3.1 Mesurer les trois habitudes

Question au public : « coller tout le dépôt pour que l'agent sache tout : combien de tokens par semaine pour 6 personnes ? »

```bash
uv run python agent_lab/measure_context.py
```

```
                    tokens   T1   T2   T3 coverage tokens_per_week  within_budget
A_paste_everything   33495  83% 100%  83%      83%      30,145,500          False
B_long_handwritten    1796  67%  29%  50%      29%       1,616,400          False
AGENTS.md              426 100% 100% 100%     100%         383,400           True

A_paste_everything does not say:
  - aucune nouvelle dépendance sans l'accord de l'équipe

B_long_handwritten does not say:
  - seuils et budgets dans requirements.yaml, jamais dans le code
  - ne jamais utiliser collections_flag_days (connue seulement après le défaut)
  - entraînement mois 1-19, test hors période mois 20-24
  ...
```

**À lire :**
- **Tout coller** : 30 millions de tokens par semaine (le chiffre grandit avec le code), et pourtant incomplet : la
  règle sur les dépendances est une décision d'équipe, elle n'est écrite nulle part dans le code.
- **Le long fichier** : 4 fois plus cher qu'`AGENTS.md`, et il oublie la variable interdite et les traces : l'agent
  risque d'écrire du code qui utilise la fuite.
- **`AGENTS.md`** : 23 lignes, tout ce qu'il faut, sous le budget de 800 tokens.

### 3.2 Ouvrir `AGENTS.md`

Commandes, règles métier, règles de trace, style. Que des faits : ni historique, ni politesse, ni code recopié.

```markdown
## Règles que le code doit respecter
- Seuils et budgets dans `requirements.yaml` ; les lire avec `frugal.config.get`, jamais en dur.
- Score : entraînement mois 1-19, test hors période (out-of-time) mois 20-24. Ne jamais utiliser
  `collections_flag_days` (connue seulement après le défaut). ...
```

## 4. Valider dans le rapport

```
4b. Coding agent context
  A_paste_everything      33,495 tokens | coverage 83% |   30,145,500 tokens/week
  B_long_handwritten       1,796 tokens | coverage 29% |    1,616,400 tokens/week
  AGENTS.md                  426 tokens | coverage 100% |      383,400 tokens/week
```

| Ce qu'on lit | C'est validé si… |
|---|---|
| `AGENTS.md` tokens | ≤ 800 (`budgets.agent_context.max_tokens`) |
| `AGENTS.md` coverage | 100 % (`quality.agent_context.min_fact_coverage`) |
| `tokens/week` | `AGENTS.md` est la ligne la plus basse **et** couvre tout |

Le garde-fou : `tests/test_agent_context.py` échoue si `AGENTS.md` dépasse 800 tokens ou oublie un fait. Il fait partie
de `uv run pytest -m perf`.

## 5. La plus-value frugale

| Variante | Tokens par tour | Couverture des tâches | Tokens par semaine |
|---|---|---|---|
| Tout coller | ~33 000 | 83 % | ~30 M |
| Long fichier écrit à la main | ~1 800 | 29 % | ~1,6 M |
| **`AGENTS.md`** | **~430** | **100 %** | **~0,4 M** |

| Question | Réponse |
|---|---|
| Quelle ressource a-t-on économisée ? | Les tokens de contexte, envoyés des centaines de fois par semaine (÷ 80 par rapport à « tout coller »). |
| Était-elle vraiment nécessaire ? | Non : l'historique, la politesse et le code recopié ne sont pas des instructions. |
| Qu'a-t-on risqué ? | Un fichier trop court oublie une règle. Parade : le test de couverture. |

**Lien AI Act :** le fichier de contexte est relu et versionné comme du code ; le code produit par l'agent passe par le
même garde-fou que le reste.

## 6. À vous (5 min)

Écrivez votre propre fichier de contexte (par exemple `mon_contexte.md`) et mesurez-le :

```bash
uv run python agent_lab/measure_context.py mon_contexte.md
```

Sous 800 tokens ? Toutes les tâches couvertes ?

<details><summary>Réponse attendue</summary>

Comparez avec `AGENTS.md` : commandes (`uv run`, `pytest -m perf`), pas de nouvelle dépendance, seuils dans
`requirements.yaml`, règles du pipeline, découpage hors période, variable interdite, régénération de la model card,
traces. Le cache de prompt réduit le prix d'un contexte répété, mais pas la place qu'il occupe ni son obsolescence.
</details>

---

**Étape précédente :** [Étape 3 – Le garde-fou](step-3.md) · **Étape suivante →** [Synthèse des leviers frugaux](synthese.md), puis [Étape 5 – La fiche finale](step-5.md)
