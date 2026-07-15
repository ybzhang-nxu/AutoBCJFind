---
name: model-provider-api
description: Integrate optional language-model providers behind AutoBCJFind's typed proposal interface without placing them in the proof boundary. Use when adding a provider, configuring an agent for ansatz or constraint proposals, enforcing structured output, or preserving deterministic offline replay.
---

# Model Provider API

## Contract

Providers may emit only schema-valid proposals such as `AddColumn`, `AddRow`, `ChangeBasis`, `RunDiagnostic`, or `StopBranch`. The harness, not the provider, decides whether a proposal is admissible or correct.

## Procedure

1. Keep provider imports optional and load them only when selected.
2. Read credentials from environment variables; never serialize secrets into prompts, artifacts, or exceptions.
3. Send compact typed diagnostics rather than unrestricted repository contents.
4. Validate structured output against the proposal schema and reject unknown fields.
5. Record provider name, model identifier, sampling settings, prompt-template hash, and response hash.
6. Provide a deterministic rule-based provider for tests and offline replay.

## Safety and Reproducibility

- Never execute provider-generated shell commands directly.
- Apply resource budgets and proposal-count limits in the harness.
- Treat provider changes as search-policy changes, not changes to the exact mathematical result.
- Preserve accepted proposals so replay does not require another model call.
