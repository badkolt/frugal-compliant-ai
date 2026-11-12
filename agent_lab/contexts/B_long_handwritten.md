# Contexte du projet pour l'assistant de code (merci de tout lire attentivement avant de faire quoi que ce soit)

Bonjour ! Merci de nous aider sur ce projet. Ce document a été écrit pour vous donner le plus de contexte
possible sur qui nous sommes, ce que nous faisons et la façon dont nous aimons travailler, afin que vous
puissiez nous être le plus utile possible. Merci de le lire en entier, même les parties qui ne semblent pas
liées à la tâche en cours, car tout est lié et le contexte est très important pour nous.

## Qui nous sommes

Nous sommes l'équipe Data Science et IA d'Acme Crédit, un organisme de crédit à la consommation. Notre équipe
a été créée il y a plusieurs années, d'abord avec deux data scientists, et s'est agrandie depuis pour accueillir
des data engineers, des ingénieurs en machine learning et, plus récemment, des personnes qui travaillent sur l'IA
générative. Nous travaillons étroitement avec la direction des risques, la relation client, la DSI et, bien sûr,
la Conformité et le DPO, qui sont des interlocuteurs très importants pour tout ce que nous faisons. Au fil des
années, nous avons construit de nombreux modèles, dont certains sont encore en production et d'autres ont été
retirés. Nous avons beaucoup appris en chemin et ce document essaie de capturer une partie de ce savoir pour que
vous ne répétiez pas nos erreurs passées.

## Historique du projet

Le projet a commencé comme une expérimentation dans un notebook. À l'époque, nous lisions les données depuis des
exports CSV fournis chaque nuit par la DSI. Le notebook a grossi jusqu'à devenir impossible à maintenir, et nous
avons donc décidé de déplacer le code dans un vrai package Python. Pendant cette migration, nous avons pris
plusieurs décisions de conception que nous allons essayer d'expliquer ici. D'abord, nous avons choisi DuckDB parce
qu'il est rapide et facile à installer. Ensuite, nous avons choisi pandas parce que tout le monde dans l'équipe le
connaît. Enfin, nous avons choisi scikit-learn pour les modèles parce que c'est la bibliothèque de référence et
qu'elle est bien documentée. Nous avons aussi envisagé d'autres bibliothèques, comme Spark, Polars ou LightGBM,
mais nous y avons renoncé pour diverses raisons que nous ne détaillerons pas ici, principalement parce que nous
voulions garder les choses simples et que leur installation sur nos portables était parfois compliquée. Certains
membres de l'équipe pensent encore que nous devrions utiliser Polars, et ce débat est toujours ouvert.

Plus tard, nous avons ajouté un second composant au projet : un assistant qui aide les conseillers à trouver les
procédures internes. Cet assistant repose sur une technique appelée RAG (génération augmentée par récupération),
qui retrouve les documents pertinents et les donne à un grand modèle de langage pour générer une réponse. Nous ne
maîtrisons pas le moteur RAG lui-même, géré par une autre équipe, et nous le traitons donc comme une boîte noire.

## Comment nous aimons travailler

Nous aimons le code propre, la bonne documentation et les tests. Merci d'écrire du code propre. Merci d'écrire
une docstring pour chaque fonction. Merci de respecter la PEP 8. Merci d'utiliser les annotations de type quand
c'est pertinent. Merci de ne pas écrire de fonctions trop longues. Merci d'utiliser des noms de variables parlants.
Merci d'éviter les variables globales. Merci d'écrire des commentaires quand le code n'est pas évident, mais
d'éviter ceux qui répètent simplement le code. Merci de préférer la lisibilité à l'astuce. Merci de vérifier que
votre code fonctionne sous Windows, macOS et Linux, car les membres de l'équipe utilisent des systèmes différents.
Merci de toujours lancer le code depuis la racine du projet avec `uv run`, par exemple
`uv run python -m frugal.pipeline`. Merci de ne pas utiliser de commandes propres à bash dans les instructions
que vous donnez, car certains collègues sont sous Windows.

Nous aimons les petits commits avec des messages clairs. Nous aimons les pull requests qui font une seule chose.
Nous aimons que l'on explique pourquoi on a fait un changement, et pas seulement ce que l'on a changé. Nous
relisons chaque pull request et attendons de l'auteur qu'il réponde à chaque commentaire. Nous ne fusionnons pas
le vendredi.

## Les données

Toutes les données de ce dépôt sont synthétiques : elles ont été générées par un script et ne correspondent à
aucun client réel. Merci néanmoins de les traiter comme si elles étaient réelles, car les habitudes que nous
prenons ici sont celles que nous aurons sur des données réelles. Rien ne doit quitter la machine : n'envoyez pas
de données vers des services externes, ne les collez pas dans des outils en ligne et ne les téléversez nulle part.

Les données sont générées avec `uv run python -m frugal.data_gen --scale 1`. Elles contiennent des clients, des
crédits et des paiements, une table de scoring et un corpus de procédures internes. Certains défauts ont été
injectés volontairement pour rendre les exercices réalistes : clients en double, revenus manquants, paiements
enregistrés longtemps avant leur échéance, paiements orphelins dont le crédit n'existe pas, et ainsi de suite.

## Le pipeline

Le pipeline calcule, pour chaque client, un résumé des retards de paiement. Le retard d'un paiement est le nombre
de jours entre sa date d'échéance et sa date de paiement. Si le paiement n'a pas été réglé, on utilise à la place
une date de référence, `REF_DATE = 2025-12-31`. Les retards négatifs sont ramenés à zéro. Les paiements dont
l'échéance est postérieure à la date de référence sont exclus. Quand un client apparaît plusieurs fois, on garde
l'enregistrement le plus récent, celui dont le `created_at` est le plus tardif. Les paiements dont le crédit
n'existe pas sont ignorés.

Le pipeline était autrefois très lent parce qu'il lisait des fichiers CSV et envoyait une requête par client. Il a
été optimisé et tourne maintenant en une fraction de seconde. Si vous le modifiez, merci de vérifier que le
résultat reste exactement identique à celui de l'implémentation de référence.

## Le modèle

Le score de risque de défaut est un classifieur binaire qui prédit si un crédit fera défaut dans les douze mois.
Nous l'évaluons avec le coefficient de Gini, qui vaut deux fois l'AUC moins un. Nous l'évaluions autrefois avec
un découpage aléatoire, mais nous utilisons maintenant un découpage temporel. Nous avons comparé la régression
logistique et le gradient boosting et nous avons choisi le modèle le plus simple dont la performance est
suffisamment proche de la meilleure.

## Les tests

Merci d'écrire des tests pour tout. Les tests sont dans le dossier `tests`. Merci de les lancer avant de commiter.
Nous utilisons pytest. Certains tests vérifient la performance et la qualité ; vous pouvez les lancer avec
`uv run pytest -m perf`. Merci de ne pas désactiver un test qui échoue ; corrigez plutôt le code, ou discutez du
seuil avec l'équipe.

## Le mot de la fin

Merci encore d'avoir lu ce document jusqu'au bout. Si quelque chose n'est pas clair, n'hésitez pas à demander.
Nous préférons répondre à une question plutôt que corriger un malentendu plus tard. Amusez-vous bien !
