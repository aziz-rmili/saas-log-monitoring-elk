#!/usr/bin/env bash
# Supprime tous les index de logs (logs-*) dans Elasticsearch, pour repartir de zéro.
# Elasticsearch interdit la suppression par joker (logs-*) : on supprime chaque index par son nom.
# Attention : si des fichiers sont encore dans uploads/ et que Logstash a été recréé, ils seront relus.
set -euo pipefail

ES_URL="${ES_URL:-http://localhost:9200}"

indices=$(curl -fsS "$ES_URL/_cat/indices/logs-*?h=index" || true)
if [ -z "$indices" ]; then
  echo "Aucun index logs-* à supprimer."
  exit 0
fi

for index in $indices; do
  curl -fsS -X DELETE "$ES_URL/$index" > /dev/null
  echo "Index supprimé : $index"
done
