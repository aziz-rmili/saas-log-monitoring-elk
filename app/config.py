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
