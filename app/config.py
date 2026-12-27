"""Configuration lue depuis les variables d'environnement (définies dans docker-compose.yml)."""
import os

ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "logmonitor")
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# Dossier surveillé par Logstash (monté en volume : ./uploads)
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "100"))

# Elasticsearch
LOGS_INDEX = "logs-*"
SLOW_THRESHOLD_MS = 3000          # seuil « requête lente » (réutilisé par l'alerting en semaine 5)

# Redis : durées de vie du cache (secondes)
SEARCH_CACHE_TTL = 60
STATS_CACHE_TTL = 30

# Un fichier reste « en attente » au plus 30 minutes avant de passer en « erreur »
INDEXING_TIMEOUT_MIN = 30

# Export CSV des résultats de recherche : nombre maximum de lignes (une seule requête Elasticsearch)
EXPORT_MAX_ROWS = 5000

# Une même recherche (texte + filtres) n'est ajoutée qu'une fois à l'historique dans cette fenêtre (secondes) :
# changer de page ou de tri dans l'interface relance la requête sans créer de doublon
SEARCH_HISTORY_DEDUP_SECONDS = 60

# Adresse de Kibana telle que le NAVIGATEUR de l'utilisateur la voit (page « Kibana » : iframe et lien)
KIBANA_PUBLIC_URL = os.getenv("KIBANA_PUBLIC_URL", "http://localhost:5601")
# Chemin du dashboard Kibana affiché dans la page « Kibana » (par défaut : la liste des dashboards).
# Pour ouvrir directement le vôtre : /app/dashboards#/view/<identifiant-du-dashboard>
KIBANA_DASHBOARD_PATH = os.getenv("KIBANA_DASHBOARD_PATH", "/app/dashboards")

# Alerting (worker) et module IA
ALERT_INTERVAL_SECONDS = int(os.getenv("ALERT_INTERVAL_SECONDS", "60"))
# Notification par email (valeurs lues dans .env ; le mot de passe n'est jamais versionné)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT") or "587")
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls")       # starttls, ssl ou none (tests)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "")   # Google l'affiche en 4 blocs
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")
ANOMALY_INTERVAL_SECONDS = int(os.getenv("ANOMALY_INTERVAL_SECONDS", "600"))
ANOMALY_DAYS = int(os.getenv("ANOMALY_DAYS", "30"))
ANOMALY_CONTAMINATION = float(os.getenv("ANOMALY_CONTAMINATION", "0.03"))   # part de tranches jugées anormales
