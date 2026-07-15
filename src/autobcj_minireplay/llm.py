from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cert import certificate, stable_json_hash, utc_now, write_json


@dataclass(frozen=True)
class ProviderPreset:
    """A small OpenAI-compatible provider preset.

    The harness keeps this deliberately thin: a provider is only a chat-completions
    endpoint plus an API-key environment variable.  Deterministic replay and
    certificate verification never depend on a model provider.
    """

    name: str
    api_kind: str
    base_url: str
    api_key_env: str
    default_model: str
    aliases: tuple[str, ...] = ()
    notes: str = ""


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    api_kind: str
    base_url: str
    api_key_env: str
    model: str
    timeout: float = 60.0
    extra_headers: dict[str, str] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)

    @property
    def endpoint(self) -> str:
        if self.api_kind == "mock":
            return "mock://local/chat/completions"
        if self.api_kind != "openai_chat":
            raise ValueError(f"unsupported api_kind: {self.api_kind}")
        return self.base_url.rstrip("/") + "/chat/completions"

    def redacted(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "api_kind": self.api_kind,
            "base_url": self.base_url,
            "endpoint": self.endpoint,
            "api_key_env": self.api_key_env,
            "api_key_present": bool(os.environ.get(self.api_key_env)),
            "model": self.model,
            "timeout": self.timeout,
            "extra_headers": sorted(self.extra_headers),
            "extra_body": self.extra_body,
        }


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        name="openai",
        api_kind="openai_chat",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        default_model="gpt-5.5",
        notes="OpenAI Chat Completions compatible preset. Responses API is preferable for new OpenAI-only apps, but chat keeps this adapter provider-neutral.",
    ),
    "deepseek": ProviderPreset(
        name="deepseek",
        api_kind="openai_chat",
        base_url="https://api.deepseek.com",
        api_key_env="DEEPSEEK_API_KEY",
        default_model="deepseek-v4-pro",
        notes="DeepSeek OpenAI-compatible chat-completions endpoint.",
    ),
    "glm": ProviderPreset(
        name="glm",
        api_kind="openai_chat",
        base_url="https://api.z.ai/api/paas/v4",
        api_key_env="ZAI_API_KEY",
        default_model="glm-5.2",
        aliases=("zai", "zhipu", "bigmodel"),
        notes="Z.AI/GLM OpenAI-compatible chat-completions endpoint.",
    ),
    "custom": ProviderPreset(
        name="custom",
        api_kind="openai_chat",
        base_url="${OPENAI_COMPATIBLE_BASE_URL}",
        api_key_env="OPENAI_COMPATIBLE_API_KEY",
        default_model="${OPENAI_COMPATIBLE_MODEL}",
        aliases=("openai-compatible",),
        notes="Any provider exposing an OpenAI-compatible /chat/completions endpoint.",
    ),
    "mock": ProviderPreset(
        name="mock",
        api_kind="mock",
        base_url="mock://local",
        api_key_env="MOCK_API_KEY",
        default_model="mock-agent",
        notes="Offline deterministic provider used by tests and dry demos.",
    ),
}

_ALIAS_TO_PROVIDER: dict[str, str] = {}
for _name, _preset in PROVIDER_PRESETS.items():
    _ALIAS_TO_PROVIDER[_name] = _name
    for _alias in _preset.aliases:
        _ALIAS_TO_PROVIDER[_alias] = _name


ROLE_PROMPTS: dict[str, str] = {
    "planner": "You are the read-only planner for an exact one-loop BCJ replay harness. Break work into testable steps. Do not claim mathematical success.",
    "math-critic": "You are a skeptical mathematical reviewer. Check quotient, prescription, rank, and certificate logic. Treat machine certificates as the source of truth.",
    "implementer": "You are an implementation assistant. Propose minimal patches and tests. Do not edit golden certificates to hide failures.",
    "test-author": "You write unit, golden, metamorphic, and API-boundary tests for a deterministic scientific harness.",
    "relation-miner": "You inspect kernels, obstructions, rank jumps, and residuals to propose relation or column/row templates. Mark all hypotheses as unverified.",
    "release-reviewer": "You review release hygiene, provenance, API-key safety, reproducibility, and clean replay boundaries.",
}

STRUCTURED_OUTPUT_SUFFIX = """
Return a compact JSON object with exactly these top-level keys:
status, hypothesis, changed_files, commands_run, tests, artifacts, remaining_failures, mathematical_claims, next_replay_command.
Use mathematical_claims only for claims that still require verifier promotion.
""".strip()


def list_provider_presets() -> list[dict[str, Any]]:
    return [
        {
            "name": preset.name,
            "aliases": list(preset.aliases),
            "api_kind": preset.api_kind,
            "base_url": preset.base_url,
            "api_key_env": preset.api_key_env,
            "default_model": preset.default_model,
            "notes": preset.notes,
        }
        for preset in PROVIDER_PRESETS.values()
    ]


def resolve_provider(
    name: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    api_key_env: str | None = None,
    timeout: float = 60.0,
    extra_body: dict[str, Any] | None = None,
) -> ProviderConfig:
    key = _ALIAS_TO_PROVIDER.get(name.lower())
    if key is None:
        raise ValueError(f"unknown provider {name!r}; known providers: {sorted(PROVIDER_PRESETS)}")
    preset = PROVIDER_PRESETS[key]
    resolved_base_url = base_url or preset.base_url
    resolved_model = model or preset.default_model
    if resolved_base_url.startswith("${") and resolved_base_url.endswith("}"):
        env_name = resolved_base_url[2:-1]
        resolved_base_url = os.environ.get(env_name, "")
    if resolved_model.startswith("${") and resolved_model.endswith("}"):
        env_name = resolved_model[2:-1]
        resolved_model = os.environ.get(env_name, "")
    resolved_api_key_env = api_key_env or preset.api_key_env
    if preset.name == "custom" and (not resolved_base_url or not resolved_model):
        raise ValueError(
            "custom provider requires --base-url and --model, or OPENAI_COMPATIBLE_BASE_URL and OPENAI_COMPATIBLE_MODEL"
        )
    return ProviderConfig(
        name=preset.name,
        api_kind=preset.api_kind,
        base_url=resolved_base_url,
        api_key_env=resolved_api_key_env,
        model=resolved_model,
        timeout=timeout,
        extra_body=extra_body or {},
    )


def load_context_text(path: Path | None, *, max_chars: int = 20_000) -> str:
    if path is None:
        return ""
    text = path.read_text(encoding="utf-8")
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n\n[truncated to {max_chars} characters]"


def build_agent_messages(
    *,
    role: str,
    prompt: str,
    context: str | dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    if role not in ROLE_PROMPTS:
        raise ValueError(f"unknown role {role!r}; known roles: {sorted(ROLE_PROMPTS)}")
    if isinstance(context, dict):
        context_text = json.dumps(context, ensure_ascii=False, indent=2, sort_keys=True)
    else:
        context_text = context or ""
    user_parts = [prompt.strip()]
    if context_text.strip():
        user_parts.append("\nHarness context / certificate excerpt:\n" + context_text.strip())
    return [
        {"role": "system", "content": ROLE_PROMPTS[role] + "\n" + STRUCTURED_OUTPUT_SUFFIX},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]


def _mock_response(config: ProviderConfig, messages: list[dict[str, str]]) -> dict[str, Any]:
    payload = {
        "status": "mocked",
        "hypothesis": "No external model was called; this is an offline provider-boundary check.",
        "changed_files": [],
        "commands_run": [],
        "tests": [],
        "artifacts": [],
        "remaining_failures": [],
        "mathematical_claims": [],
        "next_replay_command": "make replay-5pt && make verify",
        "request_hash": stable_json_hash({"provider": config.redacted(), "messages": messages}),
    }
    return {
        "provider": config.name,
        "model": config.model,
        "created_at": utc_now(),
        "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        "usage": {},
        "raw_response_hash": stable_json_hash(payload),
    }


def build_chat_payload(
    config: ProviderConfig,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "stream": False,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature
    payload.update(config.extra_body)
    return payload


def dry_run_request(
    config: ProviderConfig,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    return {
        "status": "DRY_RUN",
        "provider": config.redacted(),
        "request": build_chat_payload(config, messages, max_tokens=max_tokens, temperature=temperature),
    }


def call_chat_completion(
    config: ProviderConfig,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    if config.api_kind == "mock":
        return _mock_response(config, messages)
    if config.api_kind != "openai_chat":
        raise ValueError(f"unsupported api_kind: {config.api_kind}")
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        raise RuntimeError(f"missing API key environment variable: {config.api_key_env}")

    payload = build_chat_payload(config, messages, max_tokens=max_tokens, temperature=temperature)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        **config.extra_headers,
    }
    request = urllib.request.Request(config.endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:  # pragma: no cover - real network path
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"provider HTTP {exc.code}: {detail[:1000]}") from exc
    except urllib.error.URLError as exc:  # pragma: no cover - real network path
        raise RuntimeError(f"provider request failed: {exc}") from exc

    parsed = json.loads(raw.decode("utf-8"))
    choices = parsed.get("choices") or []
    content = ""
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content") or ""
    return {
        "provider": config.name,
        "model": config.model,
        "created_at": utc_now(),
        "content": content,
        "usage": parsed.get("usage", {}),
        "raw_response_hash": stable_json_hash(parsed),
    }


def agent_interaction_certificate(
    *,
    stage_id: str,
    role: str,
    provider_config: ProviderConfig,
    prompt: str,
    response: dict[str, Any],
    spec_hash: str = "",
) -> dict[str, Any]:
    claims = {
        "role": role,
        "provider": provider_config.redacted(),
        "prompt_hash": stable_json_hash(prompt),
        "response_hash": stable_json_hash(response),
        "usage": response.get("usage", {}),
        "content_preview": (response.get("content") or "")[:500],
        "llm_can_promote_math_claims": False,
        "semantic_checks": {
            "api_key_not_serialized": "Authorization" not in json.dumps(response, ensure_ascii=False),
            "provider_config_redacted": not provider_config.redacted().get("api_key_present") or provider_config.api_key_env in json.dumps(provider_config.redacted()),
        },
    }
    return certificate(
        certificate_type="AgentInteractionCertificate",
        stage_id=stage_id,
        claims=claims,
        spec_hash=spec_hash,
        notes="LLM/provider interaction record. This is advisory only and never promotes mathematical claims.",
    )


def run_agent_call(
    *,
    provider: str,
    role: str,
    prompt: str,
    context: str | dict[str, Any] | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key_env: str | None = None,
    timeout: float = 60.0,
    max_tokens: int | None = None,
    temperature: float | None = None,
    extra_body: dict[str, Any] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    config = resolve_provider(
        provider,
        model=model,
        base_url=base_url,
        api_key_env=api_key_env,
        timeout=timeout,
        extra_body=extra_body,
    )
    messages = build_agent_messages(role=role, prompt=prompt, context=context)
    if dry_run:
        return dry_run_request(config, messages, max_tokens=max_tokens, temperature=temperature)
    return call_chat_completion(config, messages, max_tokens=max_tokens, temperature=temperature)


def write_agent_artifacts(
    *,
    out_dir: Path,
    stage_id: str,
    role: str,
    prompt: str,
    provider_config: ProviderConfig,
    response: dict[str, Any],
    spec_hash: str = "",
) -> dict[str, Path]:
    interaction_path = write_json(out_dir / "agent_interaction.json", response)
    cert = agent_interaction_certificate(
        stage_id=stage_id,
        role=role,
        provider_config=provider_config,
        prompt=prompt,
        response=response,
        spec_hash=spec_hash,
    )
    cert_path = write_json(out_dir / "AgentInteractionCertificate.json", cert)
    return {"interaction": interaction_path, "certificate": cert_path}
