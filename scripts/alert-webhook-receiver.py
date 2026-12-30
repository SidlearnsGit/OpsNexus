#!/usr/bin/env python3
"""Free, zero-dependency Alertmanager local webhook receiver for OpsNexus v3 verification.

Listens on 127.0.0.1:9999/alerts by default, logs received JSON alert payloads
with UTC timestamps to stdout and an optional evidence log file.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any


def make_handler(output_file: Path | None) -> type[BaseHTTPRequestHandler]:
    class AlertWebhookHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/alerts":
                self.send_response(404)
                self.end_headers()
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(min(length, 1_048_576))
            try:
                payload: Any = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.send_response(400)
                self.end_headers()
                return

            record = {
                "received_at": datetime.now(UTC).isoformat(),
                "path": self.path,
                "alerts_count": len(payload.get("alerts", [])) if isinstance(payload, dict) else 0,
                "status": payload.get("status", "unknown") if isinstance(payload, dict) else "unknown",
                "payload": payload,
            }
            line = json.dumps(record)
            print(line, flush=True)
            if output_file is not None:
                output_file.parent.mkdir(parents=True, exist_ok=True)
                with output_file.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"received"}')

        def log_message(self, format: str, *args: object) -> None:
            return

    return AlertWebhookHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Local Alertmanager webhook receiver")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9999)
    parser.add_argument("--output", default="", help="Optional JSONL evidence output file")
    args = parser.parse_args()

    output_path = Path(args.output) if args.output else None
    server = HTTPServer((args.host, args.port), make_handler(output_path))
    print(f"Listening for Alertmanager webhooks on http://{args.host}:{args.port}/alerts", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped alert webhook receiver.", file=sys.stderr)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
