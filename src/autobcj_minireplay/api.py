from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .llm import (
    build_agent_messages,
    call_chat_completion,
    dry_run_request,
    list_provider_presets,
    load_context_text,
    resolve_provider,
)
from .replay import run_replay, verify_replay_bundle
from .spec import load_spec


def _json_response(status: int, payload: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
    return (
        status,
        {"Content-Type": "application/json; charset=utf-8"},
        (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


def _resolve_under(root: Path, maybe_path: str | None, *, default: str | None = None) -> Path:
    raw = maybe_path or default
    if raw is None:
        raise ValueError("missing path")
    path = Path(raw)
    if not path.is_absolute():
        path = root / path
    resolved = path.resolve()
    root_resolved = root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"path escapes API root: {raw}") from exc
    return resolved


def _compile_payload(spec_path: Path) -> dict[str, Any]:
    spec = load_spec(spec_path)
    return {
        "status": "COMPILED",
        "stage_id": spec["stage_id"],
        "theory": spec.get("theory"),
        "prescription": spec.get("prescription"),
        "unknowns": spec.get("unknowns"),
    }


def _verify_payload(summary_path: Path) -> dict[str, Any]:
    return verify_replay_bundle(summary_path)


def _llm_request_payload(body: dict[str, Any], root: Path, *, dry_run: bool) -> dict[str, Any]:
    provider_name = str(body.get("provider", "mock"))
    config = resolve_provider(
        provider_name,
        model=body.get("model"),
        base_url=body.get("base_url"),
        api_key_env=body.get("api_key_env"),
        timeout=float(body.get("timeout", 60.0)),
        extra_body=body.get("extra_body") or {},
    )
    context: str | dict[str, Any] | None = body.get("context")
    if body.get("context_path"):
        context = load_context_text(_resolve_under(root, str(body["context_path"])))
    messages = build_agent_messages(
        role=str(body.get("role", "planner")),
        prompt=str(body.get("prompt", "Review this harness state.")),
        context=context,
    )
    max_tokens = body.get("max_tokens")
    temperature = body.get("temperature")
    if dry_run:
        return dry_run_request(
            config,
            messages,
            max_tokens=None if max_tokens is None else int(max_tokens),
            temperature=None if temperature is None else float(temperature),
        )
    return call_chat_completion(
        config,
        messages,
        max_tokens=None if max_tokens is None else int(max_tokens),
        temperature=None if temperature is None else float(temperature),
    )


def handle_api_request(method: str, path: str, body: dict[str, Any] | None, *, root: Path | None = None) -> tuple[int, dict[str, str], bytes]:
    root = (root or Path.cwd()).resolve()
    body = body or {}
    route = urlparse(path).path.rstrip("/") or "/"
    try:
        if method == "GET" and route == "/health":
            return _json_response(200, {"status": "ok", "project": "AutoBCJ-MinReplay"})
        if method == "GET" and route == "/providers":
            return _json_response(200, {"providers": list_provider_presets()})
        if method == "POST" and route == "/compile":
            spec_path = _resolve_under(root, body.get("spec"), default="specs/5pt_Q_survival.yaml")
            return _json_response(200, _compile_payload(spec_path))
        if method == "POST" and route == "/replay":
            spec_path = _resolve_under(root, body.get("spec"), default="specs/5pt_Q_survival.yaml")
            out_dir = _resolve_under(root, body.get("out"), default="artifacts/api")
            summary = run_replay(load_spec(spec_path), out_dir)
            return _json_response(200 if summary.get("status") == "VERIFIED" else 500, summary)
        if method == "POST" and route == "/verify":
            summary_path = _resolve_under(root, body.get("summary"), default="artifacts/reports/replay_summary.json")
            payload = _verify_payload(summary_path)
            return _json_response(200 if payload["status"] == "PASS" else 422, payload)
        if method == "POST" and route == "/llm/dry-run":
            return _json_response(200, _llm_request_payload(body, root, dry_run=True))
        if method == "POST" and route == "/llm/ask":
            return _json_response(200, _llm_request_payload(body, root, dry_run=False))
    except Exception as exc:  # intentionally returned as JSON for local harness clients
        return _json_response(400, {"status": "ERROR", "error_type": type(exc).__name__, "error": str(exc)})
    return _json_response(404, {"status": "NOT_FOUND", "method": method, "path": route})


class HarnessAPIHandler(BaseHTTPRequestHandler):
    root: Path = Path.cwd()

    def _read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _send(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        status, headers, body = handle_api_request("GET", self.path, {}, root=self.root)
        self._send(status, headers, body)

    def do_POST(self) -> None:  # noqa: N802
        try:
            payload = self._read_body()
        except Exception as exc:
            status, headers, body = _json_response(400, {"status": "ERROR", "error": f"invalid JSON: {exc}"})
        else:
            status, headers, body = handle_api_request("POST", self.path, payload, root=self.root)
        self._send(status, headers, body)

    def log_message(self, format: str, *args: object) -> None:  # pragma: no cover - keep CLI quiet by default
        return


def serve(*, host: str = "127.0.0.1", port: int = 8765, root: Path | None = None) -> None:
    handler = type("BoundHarnessAPIHandler", (HarnessAPIHandler,), {"root": (root or Path.cwd()).resolve()})
    server = ThreadingHTTPServer((host, port), handler)
    try:
        server.serve_forever()
    finally:  # pragma: no cover
        server.server_close()
