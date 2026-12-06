# Glossaire

Les termes de la démo, regroupés par thème. La colonne « Étape » indique où le terme apparaît pour la première fois.
Le détail des tables et des fichiers est dans le [dictionnaire des données](donnees.md).

---

## Frugalité et mesure

| Terme | Définition | Étape |
|---|---|---|
| **IA frugale** | Concevoir et exploiter un système d'IA avec le strict minimum de ressources nécessaires à l'usage visé (calcul, mémoire, données, tokens, matériel). La question est « combien ça coûte par unité de valeur produite ? », pas « jusqu'où réduire ? ». | 0 |
| **Ressource (indicateur)** | Ce qu'on mesure faute de mesurer l'énergie directement : temps d'exécution, mémoire, lignes lues, Mo lus, nombre de variables, tokens. Moins de temps et de gaspillage sur le même matériel, c'est moins d'énergie. | 0 |
| **Seuil de qualité** | La qualité minimale acceptable (ex. Gini ≥ 0,45). En dessous, une option moins chère est refusée. Écrit dans `requirements.yaml` avant de mesurer. | 0 |
| **Budget** | La ressource maximale qu'on accepte de dépenser (ex. ≤ 500 tokens par question). Écrit dans `requirements.yaml`. | 0 |
| **Médiane** | La valeur du milieu quand on trie plusieurs mesures. Moins sensible qu'une moyenne à une mesure accidentellement lente. | 1 |
| **p90** | Le temps sous lequel tombent 90 % des mesures : il montre les mauvais cas. | 1 |
| **Lignes lues (`rows_scanned`)** | Nombre de lignes que le lecteur renvoie du stockage : toutes les lignes des CSV pour la version lente ; pour la version rapide, les lignes que le lecteur Parquet renvoie après ses filtres. Le même chiffre sur toutes les machines. | 1 |
| **Mo lus (`bytes_read`)** | Volume réellement lu sur le disque. Un fichier Parquet permet de ne lire que les colonnes utiles. | 1 |
| **Mémoire Python au pic (`peak_py_mb`)** | La mémoire maximale allouée par Python pendant un run (mesurée par `tracemalloc`). Elle ne voit pas la mémoire interne de SQLite, d'Arrow ou de NumPy. | 1 |

## Données et pipeline (étape 1)

| Terme | Définition |
|---|---|
| **Pipeline** | Un enchaînement de traitements qui transforme des données brutes en un résultat (ici, un résumé des retards par client). |
| **CSV** | Fichier texte, une ligne par enregistrement. Simple, mais il faut lire tout le fichier même pour une seule colonne. |
| **Parquet** | Format de fichier rangé par colonne et compressé. On peut lire une seule colonne, et le nombre de lignes est stocké dans l'en-tête. |
| **SQLite** | Base de données SQL contenue dans un seul fichier, incluse dans Python : rien à installer, pas de serveur. Utilisée par `frugal.sql` et par la référence du pipeline. |
| **Plan d'exécution** | Comment la base va répondre : `SCAN` = toute la table est parcourue ; `SEARCH ... USING INDEX` = seules les lignes utiles sont lues grâce à un index. |
| **Index** | Une copie triée d'une ou plusieurs colonnes, qui permet de trouver des lignes sans parcourir toute la table. |
| **pyarrow** | La bibliothèque qui lit les fichiers Parquet : elle n'ouvre que les colonnes demandées et filtre les lignes à la lecture. |
| **Projection de colonnes** | Ne lire que les colonnes nécessaires (`SELECT customer_id, region` plutôt que `SELECT *`). |
| **Requête N+1** | Une boucle qui envoie une requête par élément (ici une par client, ≈ 3 000) au lieu d'une seule requête pour tous. C'est 91 % du temps de la version lente. |
| **`apply` (pandas)** | Appliquer une fonction Python ligne par ligne. Lent par rapport à une opération sur toute la colonne ou en SQL. |
| **Filtrer avant de joindre** | Réduire chaque table aux lignes utiles avant de les assembler, pour ne pas assembler des millions de lignes qu'on jettera ensuite. |
| **Jointure** | Assembler deux tables sur une clé commune (ex. paiements et crédits sur `credit_id`). |
| **Paiement orphelin** | Un paiement rattaché à un crédit qui n'existe pas. À ignorer. |
| **Dédoublonnage** | Garder une seule fiche par client quand il en existe plusieurs. Règle de la démo : la plus récente (`created_at`). |
| **Implémentation de référence (`reference_summary`)** | Une troisième version du calcul, écrite séparément, simple, jamais optimisée. Toute version optimisée doit donner le même résultat qu'elle. |
| **`max abs diff`** | Le plus grand écart trouvé entre deux résultats, sur tous les chiffres. 0 = identiques. |

## Modèle de score (étape 2)

| Terme | Définition |
|---|---|
| **Score de risque de défaut** | Un modèle qui estime la probabilité qu'un client ne rembourse pas son crédit. Il aide le conseiller, il ne décide pas. |
| **Défaut (`default_12m`)** | La cible à prédire : 1 si le client fait défaut dans les 12 mois, 0 sinon. Environ 6 % de défauts. |
| **Variable (feature)** | Une information sur le dossier utilisée par le modèle (ex. taux d'endettement). Chaque variable doit être collectée, gouvernée, surveillée et expliquée. |
| **AUC** | Prenez au hasard un client en défaut et un client qui rembourse : l'AUC est la probabilité que le score donne un risque plus élevé au premier. 0,5 = hasard, 1 = parfait. |
| **Gini** | La même information que l'AUC, sur une échelle de 0 (hasard) à 1 (parfait) : **Gini = 2 × AUC − 1**. Un bon score de crédit réel est entre 0,4 et 0,6 ; au-dessus de 0,8, c'est suspect. |
| **AUC univariée** | L'AUC d'une seule variable, utilisée seule comme score. En crédit, une variable seule dépasse rarement 0,65 : au-dessus de 0,9, on soupçonne une fuite. |
| **Fuite (en anglais « leak », « data leakage »)** | Une variable qui contient la réponse qu'on cherche à prédire, parce qu'elle n'est connue qu'après l'événement. Ici `collections_flag_days` (jours en recouvrement) : on n'entre en recouvrement qu'après un défaut. Le modèle semble excellent en test et s'effondre en production. |
| **Découpage aléatoire** | Tirer au hasard les dossiers d'apprentissage et de test. Les mois sont mélangés : le modèle « voit » un peu le futur, et le Gini est gonflé. |
| **Découpage hors période (out-of-time, OOT)** | Apprendre sur le passé (mois 1 à 19), tester sur le futur (mois 20 à 24), comme en production. C'est l'évaluation honnête. |
| **Dérive** | Les données changent avec le temps (ici, un peu plus de défauts sur les mois récents). Le test hors période la fait apparaître. |
| **KS (Kolmogorov-Smirnov)** | Autre mesure de séparation entre bons et mauvais payeurs (0 à 1). Affichée pour information. |
| **Brier** | L'écart moyen entre la probabilité prédite et ce qui s'est passé (0 = parfait). Vérifie que les probabilités sont réalistes, pas seulement le classement. Seuil : ≤ 0,06. |
| **Régression logistique (`logreg`)** | Modèle linéaire simple, rapide, facile à expliquer : chaque variable a un poids. |
| **Gradient boosting (`hgb`)** | Modèle fait de nombreux petits arbres de décision. Plus puissant, plus coûteux, moins facile à expliquer. |
| **Quasi-doublons** | Variables presque identiques à une autre (suffixes `_v2`, `_3m_avg`, corrélation > 0,9). Elles n'apportent rien de plus. |
| **Courbe du coude** | La qualité en fonction du nombre de variables ou de lignes : elle monte puis plafonne. Au-delà du coude, on paie sans gagner. |
| **Tolérance (`elbow_tolerance_gini`)** | L'écart de Gini qu'on accepte pour un modèle plus simple (0,01 = 1 point). Décision métier et risques. |
| **Model card (`MODEL_CARD.md`)** | La fiche d'identité du modèle : usage prévu, données, variables, performance, limites, validation. Générée à partir du run. |

## Garde-fou (étape 3)

| Terme | Définition |
|---|---|
| **Garde-fou** | Des tests automatiques qui échouent si le code devient plus lent, plus gourmand ou faux. Lancés par `uv run pytest -m perf`. |
| **Régression** | Un changement qui dégrade le résultat ou la performance par rapport à avant. |
| **Budget relatif** | Le temps mesuré en multiple d'une requête de référence lancée sur la même machine (ex. ≤ 5×), plutôt qu'en secondes. Il ne dépend pas de la vitesse de la machine. |
| **Budget déterministe** | Une mesure qui donne toujours le même résultat (lignes lues, nombre de variables) : le test ne peut pas être instable. |
| **Hook pre-commit** | Un script que Git lance avant chaque commit (`hooks/pre-commit`) : ici le garde-fou ; s'il échoue, le commit est refusé. |
| **CI (intégration continue)** | Les tests lancés automatiquement sur un serveur à chaque envoi de code (job `perf-guard` dans `.gitlab-ci.yml`). |
| **`allow_failure`** | Option de CI : un échec est signalé mais ne bloque pas, le temps de stabiliser les budgets. |
| **`FRUGAL_REGRESSION`** | Variable d'environnement de la démo qui simule une régression : `apply` (lent mais juste), `dedup` (rapide mais faux), `top_k` (trop de sources RAG). |

## LLM, RAG et agent (étape 4)

| Terme | Définition |
|---|---|
| **LLM** | Grand modèle de langage : il lit un texte (le prompt) et rédige une réponse. |
| **Token** | L'unité de texte facturée et traitée par un LLM (environ 4 caractères, ou ¾ de mot). Plus de tokens = plus de coût, de latence et d'énergie. |
| **Prompt / contexte** | Tout le texte envoyé au LLM : la question, les sources, les instructions. |
| **RAG** | « Génération augmentée par recherche » : on cherche des passages de documents pertinents (les sources), puis on les donne au LLM pour qu'il rédige la réponse. |
| **Source (chunk)** | Un passage d'environ 300 mots découpé dans un document. Noté `DOC-ID#n`. |
| **`top_k`** | Le nombre de sources envoyées au LLM (6 par défaut sur ce serveur, 3 dans la version frugale). |
| **Filtre** | Une restriction sur les documents cherchés (date de mise à jour, type de document). |
| **Boîte noire** | Un système qu'on utilise sans pouvoir le modifier (ici le moteur RAG d'une autre équipe). Le seul levier : la façon de demander. |
| **Questions de référence (golden questions)** | 12 questions dont on connaît le bon document et les faits clés : elles servent à évaluer l'assistant. |
| **`hit_rate`** | Part des questions pour lesquelles le bon document figure parmi les sources. |
| **Faits clés (`key_facts`)** | Les éléments indispensables de la réponse (ex. « 0,5 % », « 150 € ») ; on mesure la part présente dans la réponse. |
| **Diagnostic `retrieval` / `generation` / `ok`** | `retrieval` : le bon document n'a pas été trouvé ; `generation` : trouvé, mais le fait manque dans la réponse ; `ok` : tout y est. |
| **Tokens par bonne réponse (`tokens_per_ok`)** | Tokens dépensés divisés par le nombre de réponses complètes : le coût d'une réponse utile, la vraie mesure frugale. |
| **Stub** | Un simulateur hors ligne qui joue le rôle du LLM : déterministe, gratuit, il estime les tokens (caractères / 4). |
| **Agent de code** | Un assistant (Claude Code, Copilot…) qui lit et modifie le code. Il relit son fichier de contexte à chaque tour. |
| **`AGENTS.md`** | Le fichier de contexte court et versionné de l'agent : commandes, règles métier, règles de trace. |
| **Couverture** | Part des faits nécessaires à chaque tâche que le fichier de contexte mentionne. Objectif : 100 %. |
| **Cache de prompt** | Un mécanisme qui réduit le prix d'un contexte répété ; il ne réduit ni sa taille ni son risque d'être périmé. |

## Traçabilité et AI Act

| Terme | Définition | Étape |
|---|---|---|
| **AI Act** | Le règlement européen sur l'IA. Les obligations dépendent du niveau de risque du système. Dans la démo : lecture d'ingénieur, à confirmer par la Conformité et le DPO. | 0 |
| **Haut risque** | Catégorie de l'AI Act qui inclut l'évaluation de la solvabilité de personnes physiques (annexe III). Obligations : documentation, traçabilité, contrôle humain, exactitude. | 0 |
| **Transparence** | Obligation d'informer l'utilisateur qu'il échange avec une IA, et ici de citer les sources de chaque réponse. | 0 |
| **Contrôle humain** | Une personne garde la décision et peut passer outre ; une personne nommée valide chaque run important. | 0 |
| **DPO** | Délégué à la protection des données. | 0 |
| **Run** | Une exécution d'une commande de la démo, avec ses paramètres et ses résultats. | 1 |
| **Journal des runs (`trace/runs.jsonl`)** | Un fichier où chaque run ajoute une ligne : quand, quel code, quelles données, quels paramètres, quels résultats, qui a validé. | 1 |
| **`run_id`** | L'identifiant unique d'un run : étape + date et heure. | 1 |
| **`data_version`** | Une empreinte des données (calculée sur `data/manifest.json`). Même empreinte = mêmes données. | 0 |
| **`code_version`** | Le commit git du code utilisé. Suffixe `-dirty` : le code avait des modifications non commitées. | 1 |
| **JSON Lines (`.jsonl`)** | Un fichier texte avec un objet JSON par ligne. `frugal.sql` le charge en table (`runs`, `rag_answers`) ; les champs imbriqués se lisent avec `json_extract`. | 1 |
| **Validation** | Une ligne du journal (`step = validation`) qui dit quelle personne a validé quel run, et quand. | 2 |
