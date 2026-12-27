# Scénario de la vidéo de démonstration (environ 6 minutes)

Préparation : `docker compose up -d --build`, fichier de 200 000 logs déjà indexé, `.env` rempli pour l'email.

| Temps | À montrer | À dire |
|---|---|---|
| 0:00 | Schéma d'architecture du rapport | Objectif, scénario SaaS, les services |
| 0:40 | Page Accueil | Indicateurs, graphiques, état des services |
| 1:20 | Upload : essayer un PDF, puis un Excel | Formats filtrés, aperçu, statut « indexé » |
| 2:10 | Recherche « databse timout » avec service billing | Correction des fautes, plusieurs mots, filtres à cocher |
| 3:00 | Détail d'un log, export CSV, historique | MongoDB et cache Redis |
| 3:30 | Page Kibana | Les 3 visualisations |
| 4:10 | `python3 scripts/simulate_incident.py`, page Alertes, boîte mail | Alerte déclenchée, email reçu |
| 5:00 | Page Anomalies IA | Pourquoi Isolation Forest, 42/42 contre 17/42, limites |
| 5:40 | Onglet Actions sur GitHub | 138 tests, pipeline vert |
