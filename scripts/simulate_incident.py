#!/usr/bin/env python3
"""Démonstration : envoie 200 logs lents et en erreur, datés des 5 dernières minutes, sur le service billing.

    python3 scripts/simulate_incident.py          # aucune bibliothèque à installer
L'alerte « temps de réponse > 3 s » doit se déclencher en moins de deux minutes.
"""
import random
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

URL = "http://localhost:8000/api/v1/files"


def main():
    now = datetime.now(timezone.utc)
    lines = ["@timestamp,level,service,endpoint,http_status,response_time_ms,user_id,client_ip,message"]
    for _ in range(200):
        ts = (now - timedelta(seconds=random.randint(0, 300))).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        lines.append(f"{ts},ERROR,billing,/api/v1/invoices,503,{random.uniform(3500, 8000):.1f},"
                     f"user_{random.randint(1, 300)},203.0.113.{random.randint(1, 250)},Database connection timeout")
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="incident_demo.csv"\r\n'
            f"Content-Type: text/csv\r\n\r\n" + "\n".join(lines) + f"\n\r\n--{boundary}--\r\n").encode()
    request = urllib.request.Request(URL, data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        print("Incident envoyé :", response.status)


if __name__ == "__main__":
    main()
