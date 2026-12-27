# LogMonitor — Monitoring et analyse de logs (ELK, NoSQL, Web)

Scénario D (application SaaS). Plateforme où l'on dépose des logs, indexés par Logstash dans Elasticsearch,
consultables dans Kibana et dans l'application web Flask. Tout tourne avec Docker Compose.

| Service | Rôle | Port |
|---|---|---|
| Elasticsearch 8.15 | Stockage et recherche des logs | 9200 |
| Kibana 8.15 | Visualisation | 5601 |
| Logstash 8.15 | Lecture des fichiers de `uploads/` et envoi vers Elasticsearch | — |
| MongoDB 7 | Métadonnées des fichiers, historique des recherches | 27017 |
| Redis 7 | Cache | 6379 |
| Webapp (Flask) | Interface web et API | 8000 |
| Alerting (worker) | Règles d'alerte, email, détection d'anomalies | — |
| kibana-setup | Importe le dashboard puis s'arrête | — |

## Structure du projet

```
saas-log-monitoring-elk/
├── docker-compose.yml        # tous les services
├── .env.example              # variables (copier en .env)
├── app/                      # application Flask
│   ├── routes/               #   main.py (pages web, /health), api.py (API REST /api/v1), docs.py (Swagger)
│   ├── services/             #   validation.py, search.py, cache.py, clients.py
│   ├── templates/            #   pages HTML (Bootstrap 5)
│   └── static/               #   css/, js/ et vendor/ (Bootstrap, Chart.js, DataTables, jQuery : copiés localement)
├── logstash/pipeline/        # pipeline Logstash (logs.conf : CSV et JSON)
├── elasticsearch/            # template d'index (mapping)
├── scripts/                  # génération de logs de test, template, remise à zéro
├── tests/                    # tests pytest (voir plus bas)
├── data/                     # logs de test générés (non versionnés)
├── uploads/                  # dossier surveillé par Logstash
├── kibana/                   # export du dashboard Kibana (saas-dashboard.ndjson)
├── captures/                 # captures d'écran par semaine
└── docs/                     # documentation (tests Swagger, guide Kibana)
```

## Installation sur Windows avec WSL 2

Tout se fait **dans Ubuntu (WSL)**, sauf mention contraire.

### 1. Installer WSL et Ubuntu (PowerShell en administrateur)

```powershell
wsl --install -d Ubuntu-24.04
```

Redémarrez Windows si demandé, puis ouvrez « Ubuntu » depuis le menu Démarrer et créez votre utilisateur.
Vérification : `wsl -l -v` doit afficher Ubuntu en **VERSION 2**.

### 2. Installer Docker

**Option A (recommandée) : Docker Desktop**
1. Installez Docker Desktop pour Windows.
2. Settings > General : cochez *Use the WSL 2 based engine*.
3. Settings > Resources > WSL integration : activez *Ubuntu-24.04*, puis *Apply & restart*.

**Option B : Docker Engine directement dans Ubuntu**
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # puis fermez et rouvrez le terminal Ubuntu
```

Vérification (dans Ubuntu) :
```bash
docker --version && docker compose version
```

### 3. Donner assez de mémoire à WSL

La stack ELK demande environ 4 Go. Dans Windows, créez le fichier `C:\Users\<votre_nom>\.wslconfig` :

```ini
[wsl2]
memory=6GB
processors=4
```

Puis dans PowerShell : `wsl --shutdown`, et rouvrez Ubuntu.

### 4. Récupérer le projet (dans le disque Linux, pas dans /mnt/c)

```bash
cd ~
git clone https://github.com/aziz-rmili/saas-log-monitoring-elk.git
cd saas-log-monitoring-elk
```

> Travaillez dans `~/` et non dans `/mnt/c/...` : c'est beaucoup plus rapide et évite les problèmes de droits.

### 5. Démarrer la stack

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps          # attendre que les services soient « healthy » (1 à 2 minutes)
```

### 6. Vérifier que tout répond

```bash
curl http://localhost:9200                 # infos Elasticsearch
curl http://localhost:8000/health          # {"status":"healthy", ...}
```

Dans le navigateur Windows : http://localhost:5601 (Kibana) et http://localhost:8000 (application).

### 7. Générer et injecter des logs de test

```bash
sudo apt update && sudo apt install -y python3-venv
python3 -m venv .venv && source .venv/bin/activate
pip install -r scripts/requirements.txt

python scripts/generate_logs.py        # 200 000 logs avec incidents dans data/
curl -F "file=@data/logs_test.csv" http://localhost:8000/api/v1/files
```

Le mapping Elasticsearch et le dashboard Kibana sont créés automatiquement au démarrage.
L'indexation des 200 000 logs prend quelques minutes : le fichier passe de `en_attente` à `indexé`.

## Alertes par email

1. Compte Google : activer la validation en deux étapes, puis créer un mot de passe d'application sur
   <https://myaccount.google.com/apppasswords>.
2. Renseigner dans `.env` : `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` (ce fichier n'est pas versionné).
3. `docker compose up -d`, puis page **Alertes** > « Envoyer un email de test ».

Démonstration d'une alerte : `python3 scripts/simulate_incident.py` (email en moins de deux minutes).

## Module IA : détection d'anomalies (Isolation Forest)

Chaque service est observé par tranches de 15 minutes (volume, taux d'erreurs, temps moyen, p95), comparées à
ses habitudes. Page **Anomalies IA** > « Relancer l'analyse » (aussi relancée toutes les 10 minutes).

**Pourquoi ce modèle :** aucun log n'est étiqueté « incident » (apprentissage non supervisé) ; il repère des
combinaisons inhabituelles qu'un seuil fixe ne voit pas ; il est léger (scikit-learn, sans GPU).

Mesure sur les 42 incidents injectés (`python3 scripts/evaluate_model.py`, données simulées) :

| Méthode | Précision | Rappel | F1 | Incidents détectés |
|---|---|---|---|---|
| Isolation Forest | 0,56 | 0,81 | 0,66 | 42 / 42 |
| Règle fixe (p95 > 3 s ou erreurs > 15 %) | 0,58 | 0,29 | 0,39 | 17 / 42 |

## Interface web (semaine 4)

Ouvrir <http://localhost:8000>. Les pages sont servies par Flask ; les données sont chargées par JavaScript
depuis l'API REST, et les bibliothèques (Bootstrap, Chart.js, DataTables) sont copiées dans `app/static/vendor`
(l'interface fonctionne sans accès à Internet).

| Page | Adresse | Contenu |
|---|---|---|
| Accueil | `/` | Indicateurs (logs, erreurs, fichiers), graphiques Chart.js, derniers logs, état des services |
| Upload | `/upload` | CSV, Excel (.xlsx) ou JSON : glisser-déposer, contrôle du fichier, aperçu des 10 premières lignes, progression, liste des fichiers (filtres par statut et date) |
| Recherche | `/search` | Texte libre multi-mots avec correction des fautes, filtres à cocher, périodes rapides |
| Résultats | `/results` | Tableau paginé (50 par page) et triable, détail d'un log, export CSV |
| Historique | `/history` | Recherches enregistrées dans MongoDB, bouton « Relancer » |
| Alertes | `/alerts` | Règles, alertes déclenchées, email de test |
| Anomalies IA | `/anomalies` | Tranches jugées anormales par le modèle |
| Kibana | `/kibana` | Dashboard Kibana intégré (voir [`docs/kibana_guide.md`](docs/kibana_guide.md)) |

## API REST (semaine 3)

Base : `http://localhost:8000/api/v1` — toutes les réponses sont en JSON.

**Documentation interactive (Swagger) : <http://localhost:8000/api/docs>** — chaque route peut y être testée
avec le bouton *Try it out*. La spécification est dans `app/openapi.yaml`. Les tests réalisés sont décrits dans
[`docs/tests_swagger.md`](docs/tests_swagger.md).

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/files` | Dépose un fichier CSV, Excel ou JSON Lines (champ `file`). `dry_run=true` : valide et affiche l'aperçu sans enregistrer |
| GET | `/files` | Liste des fichiers avec leur statut (`en_attente`, `indexé`, `erreur`) |
| GET | `/files/<id>` | Détail d'un fichier |
| GET | `/logs` | Recherche : `q`, `mode`, `exact`, `file`, `level`, `service`, `endpoint`, `http_status`, `from`, `to`, `sort`, `order`, `page`, `size` |
| GET | `/logs/export` | Export CSV des résultats d'une recherche (mêmes filtres que `/logs`, 5 000 lignes au plus) |
| GET | `/logs/<id>` | Détail d'un log |
| GET | `/stats` | Statistiques (total, erreurs, requêtes lentes, répartition par niveau et par service, courbe par jour) |
| GET | `/filters` | Valeurs des listes de filtres |
| GET/POST/PATCH/DELETE | `/alerts/rules` | Règles d'alerte |
| GET | `/alerts` · POST `/alerts/check`, `/alerts/test-email` | Alertes et email de test |
| GET | `/anomalies` · POST `/anomalies/run` | Module IA |
| GET | `/searches` | Historique des dernières recherches |

Exemples :
```bash
curl -F "file=@data/logs_test.json" -F "dry_run=true" http://localhost:8000/api/v1/files
curl "http://localhost:8000/api/v1/logs?level=ERROR,CRITICAL&service=billing&size=5"
curl "http://localhost:8000/api/v1/logs?q=timeout&from=2026-11-01&to=2026-11-07"
curl http://localhost:8000/api/v1/stats
```

Règles : formats CSV, Excel (.xlsx) et JSON Lines, 100 Mo maximum, UTF-8 sans BOM. Un CSV doit avoir l'en-tête
`@timestamp,level,service,endpoint,http_status,response_time_ms,user_id,client_ip,message` ;
un JSON doit contenir au moins `@timestamp`, `level`, `service` et `message`.
Un fichier invalide est refusé avec le détail des lignes en cause et n'est jamais envoyé à Logstash.

## Tests

```bash
pip install -r requirements-dev.txt
pytest                      # 138 tests, sans aucun conteneur (MongoDB, Redis et Elasticsearch sont simulés)
```

## Remise à zéro des logs

```bash
bash scripts/reset_logs.sh  # supprime les index logs-* d'Elasticsearch
```

## Voir les données dans Kibana

1. Ouvrir http://localhost:5601
2. Menu > Dashboards > *Dashboard SaaS - Monitoring des logs* (importé automatiquement)
3. Menu > Discover, data view `logs-*` : les logs s'affichent

## Commandes utiles

| Action | Commande |
|---|---|
| Voir l'état | `docker compose ps` |
| Voir les logs d'un service | `docker compose logs -f logstash` |
| Arrêter | `docker compose down` |
| Tout supprimer, données comprises | `docker compose down -v` |
| Reconstruire l'application | `docker compose up -d --build webapp` |

## Dépannage

| Problème | Solution |
|---|---|
| Elasticsearch redémarre en boucle | Manque de mémoire : augmenter `memory` dans `.wslconfig`, puis `wsl --shutdown` |
| Erreur `max virtual memory areas vm.max_map_count` | `sudo sysctl -w vm.max_map_count=262144` (Docker Desktop : `wsl -d docker-desktop sysctl -w vm.max_map_count=262144`) |
| `permission denied` sur docker | Option B : `sudo usermod -aG docker $USER`, puis rouvrir le terminal |
| Port déjà utilisé | Changer le port à gauche dans `docker-compose.yml` (ex. `"8001:8000"`) |
| Kibana n'affiche aucune donnée | Élargir la période en haut à droite, vérifier le count avec curl |
| Logstash n'indexe pas | `docker compose logs logstash` ; vérifier que le fichier est bien dans `uploads/` |

## Intégration continue

`.github/workflows/ci.yml` : tests avec couverture minimale de 70 %, puis construction de l'image Docker.

## Travail avec Git et Jira

- Branche : `LOG-<numéro du ticket>-description-courte`
- Message de commit : `LOG-<numéro> : ce qui a été fait`
