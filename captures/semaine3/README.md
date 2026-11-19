# Captures de la semaine 3 : Backend

Livrable : *un fichier uploadé est cherchable*.

| Capture | Ce qu'elle montre |
|---|---|
| ![](01_dry_run_apercu.png) | **Contrôle à blanc (`dry_run`)** : le fichier `logs_test.csv` est validé (10000 lignes) et un aperçu est renvoyé, sans rien enregistrer. |
| ![](02_fichier_invalide_refuse.png) | **Refus d'un fichier invalide** : un CSV avec un mauvais en-tête est rejeté avec le détail de l'erreur et le code HTTP 400. |
| ![](03_fichiers_indexes.png) | **Fichiers indexés** : les fichiers CSV et JSON ont le statut `indexé` (10000 logs chacun, métadonnées dans MongoDB). Elasticsearch contient 20000 logs. |
| ![](04_recherche_filtree.png) | **Recherche avec filtres** : `level=ERROR&service=billing` renvoie 268 résultats paginés, avec le fichier source de chaque log. |
| ![](05_tests_installation.png) | **Préparation des tests** : installation des dépendances de développement. |
| ![](06_tests_63_reussis.png) | **Tests automatiques** : 63 tests réussis (API, recherche, validation). |
