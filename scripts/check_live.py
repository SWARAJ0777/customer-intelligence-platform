"""Smoke check against a running local server (real data + active model)."""

from __future__ import annotations

import http.client
import json

HOST, PORT = "127.0.0.1", 8000
connection = http.client.HTTPConnection(HOST, PORT, timeout=180)


def request(method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
    payload = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if payload else {}
    connection.request(method, path, body=payload, headers=headers)
    response = connection.getresponse()
    return response.status, response.read()


for path in ("/api/health", "/api/models/active", "/api/analytics/dashboard"):
    status, body = request("GET", path)
    print(f"{path} -> {status} ({len(body)} bytes)")

status, body = request("GET", "/api/models/active")
model = json.loads(body)
print("active model:", model["version"], "k =", model["cluster_count"], "customers =", model["customer_count"])

status, body = request("GET", f"/api/models/{model['id']}/profiles")
profiles = json.loads(body)["profiles"]
medians = profiles[0]["medians"]
features = {name: max(0.0, float(medians[name])) for name in model["features"]}
status, body = request("POST", "/api/assignment/classify", {"features": features})
result = json.loads(body)
print("classify ->", status, "cluster", result["prediction"]["cluster_id"],
      "quality", result["prediction"]["quality"], "segment", result["segment"]["label"])

status, body = request("POST", "/api/reports/generate", {"kind": "segmentation", "format": "csv"})
report = json.loads(body)
status, content = request("GET", f"/api/reports/download/{report['filename']}")
print("report ->", report["filename"], "download", status, len(content), "bytes")

for path in ("/", "/datasets", "/segmentation", "/classify", "/reports"):
    status, body = request("GET", path)
    print(f"{path} -> {status} SPA shell: {'root' in body.decode()}")
