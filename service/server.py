from __future__ import annotations

import json
import mimetypes
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .lab import build_telemetry, run_model, simulate


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
PORT = int(os.environ.get("PORT", "3000"))


class LabHandler(BaseHTTPRequestHandler):
    server_version = "TracestateEvictionLab/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/healthz":
                self._json({"status": "ok"})
                return
            if parsed.path == "/api/simulate":
                self._json(simulate(_query_config(parsed.query)))
                return
            if parsed.path == "/api/telemetry":
                self._json(build_telemetry(run_model(_query_config(parsed.query))))
                return
            self._static(parsed.path)
        except (RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            self._json({"error": str(exc)}, status=500)

    def _static(self, request_path: str) -> None:
        relative = "index.html" if request_path in ("", "/") else request_path[1:]
        candidate = (PUBLIC / relative).resolve()
        if PUBLIC.resolve() not in candidate.parents or not candidate.is_file():
            self._json({"error": "not found"}, status=404)
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string: str, *args: object) -> None:
        if os.environ.get("QUIET") != "1":
            super().log_message(format_string, *args)


def _query_config(query: str) -> dict[str, str]:
    parsed = parse_qs(query)
    allowed = (
        "startingMembers",
        "addedHops",
        "hintPosition",
        "criticalTraces",
        "fallbackPercent",
    )
    return {key: parsed[key][0] for key in allowed if key in parsed}


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), LabHandler)
    print(f"tracestate eviction lab listening on http://0.0.0.0:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
