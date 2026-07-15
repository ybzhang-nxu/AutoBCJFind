from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .api import serve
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


def _parse_json_arg(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise argparse.ArgumentTypeError("JSON value must be an object")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autobcj-minireplay",
        description="Minimal five-point one-loop YM BCJ Q-sector replay harness.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_compile = sub.add_parser("compile", help="validate and summarize a StageSpec")
    p_compile.add_argument("spec", type=Path)

    p_replay = sub.add_parser("replay-5pt", help="run the full minimal five-point Q-sector replay")
    p_replay.add_argument("spec", type=Path)
    p_replay.add_argument("--out", type=Path, default=Path("artifacts"), help="artifact output directory")

    p_verify = sub.add_parser("verify", help="verify a replay_summary.json produced by replay-5pt")
    p_verify.add_argument("summary", type=Path)

    p_targets = sub.add_parser(
        "audit-5pt-targets",
        help="build the raw-target/dimension Gate-0 infrastructure bundle",
    )
    p_targets.add_argument("spec", type=Path)
    p_targets.add_argument("--out", type=Path, default=Path("artifacts/gate0-targets"))

    p_verify_targets = sub.add_parser(
        "verify-5pt-targets",
        help="strictly regenerate and verify a Gate-0 target bundle",
    )
    p_verify_targets.add_argument("bundle_root", type=Path)

    p_formula = sub.add_parser(
        "replay-5pt-current-formula",
        help=(
            "blindly solve the declared 72-column B1--B6 formula-shaped "
            "ansatz (not a general full-ansatz completeness claim)"
        ),
    )
    p_formula.add_argument("spec", type=Path)
    p_formula.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/current-formula"),
    )

    p_verify_formula = sub.add_parser(
        "verify-5pt-current-formula",
        help="strictly recompute and verify a current-formula reconstruction bundle",
    )
    p_verify_formula.add_argument("bundle_root", type=Path)

    sub.add_parser("providers", help="list built-in LLM/API provider presets")

    for name, help_text, dry_default in [
        ("llm-dry-run", "render a redacted provider request without calling a model", True),
        ("llm-ask", "call a configured provider for an advisory harness response", False),
    ]:
        p_llm = sub.add_parser(name, help=help_text)
        p_llm.set_defaults(dry_run=dry_default)
        p_llm.add_argument("--provider", default="mock", help="provider preset: openai, deepseek, glm, custom, mock")
        p_llm.add_argument("--role", default="planner", help="agent role: planner, math-critic, implementer, test-author, relation-miner, release-reviewer")
        p_llm.add_argument("--prompt", required=True, help="task prompt sent to the provider")
        p_llm.add_argument("--context-file", type=Path, help="optional certificate/report/context file")
        p_llm.add_argument("--model", help="override model name")
        p_llm.add_argument("--base-url", help="override provider base URL up to, but not including, /chat/completions")
        p_llm.add_argument("--api-key-env", help="override environment variable containing the API key")
        p_llm.add_argument("--timeout", type=float, default=60.0)
        p_llm.add_argument("--max-tokens", type=int)
        p_llm.add_argument("--temperature", type=float)
        p_llm.add_argument("--extra-body-json", help="provider-specific JSON object merged into the request body")
        p_llm.add_argument("--out", type=Path, help="optional output JSON file")

    p_serve = sub.add_parser("serve", help="start the local JSON HTTP API server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--root", type=Path, default=Path.cwd(), help="API file root; relative spec/artifact paths are resolved below this directory")

    return parser


def _run_llm_command(args: argparse.Namespace) -> int:
    extra_body = _parse_json_arg(args.extra_body_json)
    config = resolve_provider(
        args.provider,
        model=args.model,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
        timeout=args.timeout,
        extra_body=extra_body,
    )
    context = load_context_text(args.context_file) if args.context_file else ""
    messages = build_agent_messages(role=args.role, prompt=args.prompt, context=context)
    if args.dry_run:
        payload = dry_run_request(config, messages, max_tokens=args.max_tokens, temperature=args.temperature)
    else:
        payload = call_chat_completion(config, messages, max_tokens=args.max_tokens, temperature=args.temperature)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "compile":
        spec = load_spec(args.spec)
        payload = {
            "status": "COMPILED",
            "stage_id": spec["stage_id"],
            "theory": spec.get("theory"),
            "prescription": spec.get("prescription"),
            "unknowns": spec.get("unknowns"),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "replay-5pt":
        spec = load_spec(args.spec)
        summary = run_replay(spec, args.out)
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if summary.get("status") == "VERIFIED" else 2
    if args.command == "verify":
        try:
            payload = verify_replay_bundle(args.summary)
        except Exception as exc:
            payload = {
                "status": "FAIL",
                "summary": str(args.summary),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload.get("status") == "PASS" else 2
    if args.command == "audit-5pt-targets":
        from .gate0_audit import run_gate0_target_audit

        payload = run_gate0_target_audit(args.spec, args.out)
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload.get("status") == "TARGET_INFRASTRUCTURE_VERIFIED" else 2
    if args.command == "verify-5pt-targets":
        from .gate0_audit import verify_gate0_target_bundle

        try:
            payload = verify_gate0_target_bundle(args.bundle_root)
        except Exception as exc:
            payload = {
                "status": "FAIL",
                "bundle_root": str(args.bundle_root),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload.get("status") == "TARGET_INFRASTRUCTURE_VERIFIED" else 2
    if args.command == "replay-5pt-current-formula":
        from .formula_reconstruction import build_formula_reconstruction_bundle

        spec = load_spec(args.spec)
        try:
            payload = build_formula_reconstruction_bundle(args.out, spec=spec)
        except Exception as exc:
            payload = {
                "status": "FAIL",
                "spec": str(args.spec),
                "output": str(args.out),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return (
            0
            if payload.get("status") == "UNIQUE_WITHIN_FORMULA_SHAPED_ANSATZ"
            else 2
        )
    if args.command == "verify-5pt-current-formula":
        from .formula_reconstruction import (
            verify_formula_reconstruction_bundle,
        )

        manifest = args.bundle_root / "bundle_manifest.json"
        try:
            payload = verify_formula_reconstruction_bundle(manifest)
        except Exception as exc:
            payload = {
                "status": "FAIL",
                "bundle_root": str(args.bundle_root),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload.get("status") == "PASS" else 2
    if args.command == "providers":
        print(json.dumps({"providers": list_provider_presets()}, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command in {"llm-dry-run", "llm-ask"}:
        return _run_llm_command(args)
    if args.command == "serve":
        print(json.dumps({"status": "SERVING", "host": args.host, "port": args.port, "root": str(args.root)}, ensure_ascii=False))
        serve(host=args.host, port=args.port, root=args.root)
        return 0
    raise AssertionError(args.command)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
