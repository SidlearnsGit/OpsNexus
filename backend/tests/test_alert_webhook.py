"""Smoke test for scripts/alert-webhook-receiver.py (free local Alertmanager receiver)."""

from __future__ import annotations

import importlib.util
import json
import threading
import urllib.request
from http.server import HTTPServer
from pathlib import Path


def _load_receiver_module():
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "alert-webhook-receiver.py"
    spec = importlib.util.spec_from_file_location("alert_webhook_receiver", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_alert_webhook_receiver_records_payload(tmp_path: Path) -> None:
    mod = _load_receiver_module()
    out_file = tmp_path / "alerts.jsonl"
    server = HTTPServer(("127.0.0.1", 0), mod.make_handler(out_file))
    port = server.server_address[1]
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()

    body = json.dumps(
        {
            "status": "firing",
            "alerts": [{"labels": {"alertname": "OpsNexusHighErrorRate", "severity": "high"}}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/alerts",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
        assert resp.status == 200
        assert json.loads(resp.read().decode("utf-8"))["status"] == "received"

    thread.join(timeout=5)
    server.server_close()

    lines = out_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    recorded = json.loads(lines[0])
    assert recorded["status"] == "firing"
    assert recorded["alerts_count"] == 1
    assert recorded["payload"]["alerts"][0]["labels"]["alertname"] == "OpsNexusHighErrorRate"
