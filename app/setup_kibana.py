"""Importe kibana/saas-dashboard.ndjson (data view, 3 visualisations, 1 dashboard) au démarrage."""
import json
import os
import sys
import time
import urllib.request
import uuid
from pathlib import Path

KIBANA_URL = os.getenv("KIBANA_URL", "http://kibana:5601")
EXPORT = Path(os.getenv("KIBANA_EXPORT", "/kibana/saas-dashboard.ndjson"))


def wait_for_kibana(attempts: int = 120, delay: float = 5) -> None:
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f"{KIBANA_URL}/api/status", timeout=10) as response:
                if json.load(response)["status"]["overall"]["level"] == "available":
                    return
        except Exception:
            pass
        time.sleep(delay)
    sys.exit("Kibana ne répond pas")


def import_dashboard() -> dict:
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{EXPORT.name}"\r\n'
            "Content-Type: application/ndjson\r\n\r\n").encode() + EXPORT.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(f"{KIBANA_URL}/api/saved_objects/_import?overwrite=true", data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "kbn-xsrf": "true"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def main():
    wait_for_kibana()
    result = import_dashboard()
    if not result.get("success"):
        sys.exit(f"Import refusé : {result.get('errors')}")
    print(f"Dashboard Kibana importé ({result['successCount']} objets)")


if __name__ == "__main__":
    main()
