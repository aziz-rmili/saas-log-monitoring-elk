# Guide Kibana : visualisations et dashboard

Objectif de la semaine 4 : **3 visualisations** et **1 dashboard** sur les logs de l'application SaaS, exportés dans
`kibana/saas-dashboard.ndjson` puis affichés dans la page *Kibana* de l'application.

> Avant de commencer : la stack tourne (`docker compose ps`) et Elasticsearch contient des logs
> (`curl "http://localhost:9200/logs-*/_count?pretty"`). Kibana met plusieurs minutes à démarrer : attendre que
> http://localhost:5601 s'affiche.

> **Le data view, les 3 visualisations et le dashboard sont importés automatiquement** au démarrage
> (`kibana/saas-dashboard.ndjson`). Les étapes ci-dessous servent à les recréer ou à les modifier à la main.

## 0. Data view (une seule fois)

Menu ☰ → **Stack Management** → **Data Views** → *Create data view* :
- Name : `logs-*`   · Index pattern : `logs-*`   · Timestamp field : `@timestamp` → **Save**.

## 1. Choisir la période

Les logs de test couvrent environ une semaine. En haut à droite de Kibana, le sélecteur de période est par défaut sur
« Last 15 minutes » : choisir **Last 30 days** (ou « Last 90 days »). Sans cela, les graphiques sont vides.

## 2. Créer le dashboard et la première visualisation

Menu ☰ → **Dashboards** → *Create dashboard* → *Create visualization* (ouvre l'éditeur **Lens**).
Vérifier en haut à gauche que la data view est `logs-*`.

### Visualisation 1 : Temps de réponse moyen par endpoint

| Réglage Lens | Valeur |
|---|---|
| Type de graphique (menu déroulant au-dessus de l'aperçu) | **Line** |
| Horizontal axis | champ `@timestamp` (Date histogram) |
| Vertical axis | fonction **Average** du champ `response_time_ms` |
| Breakdown | **Top values** de `endpoint`, 5 valeurs |

*Ce que ça montre :* quelles adresses de l'API sont les plus lentes, et comment leur temps de réponse évolue.
Cliquer sur le titre pour le renommer : « Temps de réponse moyen par endpoint », puis **Save and return**.

### Visualisation 2 : Erreurs 5xx dans le temps

Sur le dashboard : *Create visualization* de nouveau.

| Réglage Lens | Valeur |
|---|---|
| Type de graphique | **Area** |
| Horizontal axis | `@timestamp` (Date histogram) |
| Vertical axis | onglet **Formula**, saisir : `count(kql='http_status >= 500')` |

*Ce que ça montre :* le nombre d'erreurs serveur (codes 500 à 599) au fil du temps : les pics signalent un incident.
Nom : « Erreurs 5xx dans le temps ». **Save and return**.

### Visualisation 3 : Utilisateurs actifs

| Réglage Lens | Valeur |
|---|---|
| Type de graphique | **Metric** |
| Primary metric | fonction **Unique count** du champ `user_id` |

*Ce que ça montre :* le nombre d'utilisateurs différents qui ont généré des logs sur la période choisie
(restreindre la période à « Last 1 hour » donne les utilisateurs actifs de la dernière heure).
Nom : « Utilisateurs actifs ». **Save and return**.

## 3. Mettre en page et enregistrer le dashboard

1. Déplacer et agrandir les trois panneaux à la souris (la métrique en haut, les deux graphiques en dessous).
2. Période : **Last 30 days**. Actualisation automatique : icône calendrier ⏲ → *Refresh every* **60 seconds** → *Start*.
3. **Save** : titre « Dashboard SaaS - Monitoring des logs », cocher **Store time with dashboard**.

## 4. Exporter (à versionner dans Git)

Menu ☰ → **Stack Management** → **Saved Objects** → cocher le dashboard (laisser les objets liés) →
**Export** avec *Include related objects* activé. Un fichier `export.ndjson` est téléchargé :
le renommer `saas-dashboard.ndjson` et le placer dans le dossier `kibana/` du projet, puis :

```bash
git add kibana/
git commit -m "LOG-xx Dashboard Kibana : export des visualisations"
git push
```

Pour recharger ce dashboard sur une autre machine : *Saved Objects* → **Import** → choisir ce fichier.

## 5. Afficher le dashboard dans l'application

1. Ouvrir le dashboard dans Kibana et copier son identifiant dans l'adresse :
   `http://localhost:5601/app/dashboards#/view/`**`<identifiant>`**
2. Dans `docker-compose.yml`, service `webapp`, activer la ligne :
   `- KIBANA_DASHBOARD_PATH=/app/dashboards#/view/<identifiant>`
3. Recréer les conteneurs concernés :
   ```bash
   docker compose up -d kibana webapp
   ```
   (Kibana prend quelques minutes à redémarrer.) La page http://localhost:8000/kibana affiche alors le dashboard.

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| Graphiques vides | Période trop courte : choisir « Last 30 days », ou vérifier le nombre de logs avec la commande `_count` |
| Le champ `endpoint` ou `user_id` est introuvable | Le template d'index n'a pas été créé avant l'injection : `bash scripts/reset_logs.sh`, `bash scripts/init_elasticsearch.sh`, puis redéposer les fichiers |
| Le cadre de la page *Kibana* reste blanc | Vérifier que Kibana a été recréé après la modification du `docker-compose.yml` : `curl -sI http://localhost:5601/app/dashboards`. La réponse **ne doit pas** contenir `X-Frame-Options`. En cas de doute, utiliser le bouton « Ouvrir Kibana dans un nouvel onglet » |
| Kibana « Failed to fetch » | Elasticsearch est surchargé : attendre quelques minutes, voir le dépannage du README |
