# Synthèse – les leviers frugaux de la démo

> À présenter juste avant l'étape 5 (la fiche) : ce que chaque étape a économisé, avec quel levier, et pourquoi ça marche.
>
> Termes techniques : [glossaire](glossaire.md) · Tables et fichiers : [dictionnaire des données](donnees.md)

---

## En une ligne par étape

| Étape | Ressource économisée | Levier en un mot | Garantie de qualité |
|---|---|---|---|
| 0. Cadrer | aucune, mais rend les économies défendables | seuils et budgets écrits avant de mesurer | – |
| 1. Pipeline | temps ×1 000, données lues ÷ 20 | une requête, Parquet, filtrer avant de joindre | résultat identique à la référence |
| 2. Modèle | variables 79 → 10, entraînement ÷ 3 | le modèle le plus simple qui suffit | Gini hors période ≥ 0,45 |
| 3. Garde-fou | les régressions futures | budgets testés à chaque commit | 13 tests verts |
| 4a. RAG | tokens par bonne réponse ÷ 2,6 | questions précises, filtres, 3 sources | bon document et faits clés ≥ 90 % |
| 4b. Agent | tokens de contexte ÷ 80 | fichier de contexte court et versionné | couverture des tâches 100 % |

---

## Étape 0 – Cadrer : définir « suffisant » avant d'optimiser

- **Le problème :** sans seuil, « plus petit » veut juste dire « moins bon ». On ne peut ni refuser une solution trop
  chère, ni accepter une solution plus simple.
- **Le levier :** écrire dans `requirements.yaml` les seuils de qualité (Gini ≥ 0,45, bonnes réponses ≥ 90 %…) et les
  budgets de ressources (temps, variables, tokens).
- **Pourquoi c'est frugal :** on dimensionne pour l'usage visé, pas pour le maximum possible.

## Étape 1 – Pipeline de données : ne pas faire et ne pas lire l'inutile

| Gaspillage | Levier | Pourquoi ça marche | Gain |
|---|---|---|---|
| **Une requête par client** (≈ 3 000), chacune parcourt les 5,6 M de paiements : ≈ 17 milliards de lignes parcourues | **une seule requête** pour tous les clients | le moteur parcourt les données une fois, au lieu d'une fois par client | **91 % du temps** |
| Lecture de **CSV complets**, toutes les colonnes (404 Mo) | **Parquet**, seulement les colonnes utiles | le Parquet range les données par colonne et les compresse : on ne lit que ce qui sert | **données lues ÷ 20** (2 % du temps seulement) |
| Joindre toutes les tables, puis filtrer | **filtrer avant de joindre** | seuls les paiements des crédits de Corse sont remontés (96 000 sur 5,6 M) | lignes traitées ÷ 20 |
| Retard calculé **ligne par ligne en Python** (`apply`) | une opération SQL sur toute la colonne | calcul vectorisé, sans boucle Python | 4 % du temps |

**Résultat :** 25 s → 0,03 s ; 404 Mo → 20 Mo lus ; résultat identique, prouvé par la comparaison à une référence.

**Le piège à retenir :** l'intuition accuse le CSV, la mesure accuse la boucle. On mesure avant d'optimiser.

## Étape 2 – Modèle de score : le plus simple qui suffit

| Gaspillage | Levier | Pourquoi ça marche | Gain |
|---|---|---|---|
| **80 variables**, dont 69 inutiles (20 quasi-doublons, 49 de bruit) | courbe du coude : le Gini plafonne à **10 variables** | les variables en plus n'apportent rien | 69 variables de moins à collecter, gouverner, surveiller, expliquer |
| Modèle plus puissant ou plus gros que nécessaire | règle « **le plus simple à 1 point de Gini du meilleur** » | on prend le moins coûteux parmi les modèles suffisants | entraînement **÷ 3**, mémoire **÷ 7** |
| Optimiser un **chiffre faux** (Gini 0,91 gonflé par une fuite et un découpage aléatoire) | détection de fuite + test hors période | on mesure la vraie qualité (0,50) avant de réduire | on ne paie pas pour une performance qui n'existe pas |

**À retenir :** le coût d'une variable n'est pas seulement le calcul, c'est aussi la donnée à collecter et à maintenir.

## Étape 3 – Garde-fou : conserver les gains dans le temps

- **Le problème :** la performance se dégrade en silence, un commit à la fois.
- **Le levier :** les budgets deviennent des tests lancés à chaque commit (CI) : un temps **relatif** à une requête de
  référence, et des quantités **déterministes** (lignes lues, nombre de variables, tokens).
- **Pourquoi c'est frugal :** un code 50× plus lent, ou un RAG qui renvoie trop de sources, est refusé avant d'arriver
  en production.

| Régression simulée | Test qui échoue |
|---|---|
| `FRUGAL_REGRESSION=apply` : lent mais juste | temps et mémoire |
| `FRUGAL_REGRESSION=dedup` : rapide mais faux | résultat différent de la référence |
| `FRUGAL_REGRESSION=top_k` : trop de sources RAG | tokens par question |

## Étape 4a – RAG : bien demander plutôt que tout envoyer

| Gaspillage | Levier | Pourquoi ça marche | Gain |
|---|---|---|---|
| **Questions vagues** : 0 % de bonnes réponses pour 882 tokens, donc des tokens payés pour rien | **vocabulaire des documents** | le moteur trouve le bon document | bon document trouvé : 50 % → 100 % |
| Plusieurs versions d'une même procédure envoyées ensemble | **filtre par date** | une seule source, la bonne (Q01 : 1 094 → 178 tokens) | moins de tokens, réponse juste |
| **6 sources** envoyées, les 3 dernières ne servent jamais | **3 sources** | même qualité, deux fois moins de texte envoyé au LLM | tokens par question ÷ 2 |

**Résultat :** le coût d'une **réponse utile** passe de 1 318 à 510 tokens (÷ 2,6), sans toucher au modèle ni au moteur.

## Étape 4b – Agent de code : un contexte court, payé des centaines de fois de moins

| Gaspillage | Levier | Pourquoi ça marche | Gain |
|---|---|---|---|
| **Coller tout le dépôt** : ~33 000 tokens renvoyés **à chaque tour**, et une règle d'équipe manque quand même | **`AGENTS.md` court** (~430 tokens) | le contexte est renvoyé à chaque tour de chaque conversation : un token économisé l'est des centaines de fois | ~30 M → ~0,4 M tokens par semaine (÷ 80) |
| **Long fichier écrit à la main** : 4× plus cher, et il oublie les règles clés | que des faits, versionnés et testés | couverture à 100 % avec moins de texte | moins cher **et** plus juste |

---

## Ce qui revient à chaque étape

1. **Un seuil écrit avant de mesurer** : sans lui, une économie n'est pas défendable.
2. **Une mesure avant, une mesure après**, sur le même périmètre.
3. **Un seul levier à la fois**, choisi d'après la mesure, pas d'après l'intuition.
4. **Une vérification de la qualité** : une économie qui dégrade le résultat n'en est pas une.
5. **Une trace** : quel code, quelles données, quel résultat, qui a validé.

---

**Étape précédente :** [Étape 4 – RAG et agent de code](step-4.md) · **Étape suivante →** [Étape 5 – La fiche finale](step-5.md)
