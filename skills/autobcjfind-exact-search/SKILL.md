---
name: autobcjfind-exact-search
description: Orchestrate exact constraint-feedback searches in AutoBCJFind. Use when a task supplies or needs a StageSpec, an ansatz-to-constraint inverse problem, exact rank or kernel diagnostics, finite-field reconstruction, five-point BCJ replay, or a publication-ready certificate bundle.
---

# AutoBCJFind Exact Search

Treat agents as proposal generators and the exact evaluator as the decision boundary.

## Workflow

1. Read the StageSpec and resolve every referenced input relative to the repository root.
2. Normalize variables, equations, coefficient domains, conventions, and artifact paths before evaluating a proposal.
3. Run the smallest exact diagnostic that can decide the next step:
   - If the system is inconsistent, invoke `$obstruction-columns`.
   - If a nontrivial right kernel survives, invoke `$ambiguity-rows` or `$stage-s-classification`.
   - If graph routing, quotienting, symmetry, or cuts are not yet canonical, invoke the matching structural skill first.
   - If the exact system closes over several primes, invoke `$rational-lift`.
4. Accept only typed proposals. Record the proposal, evaluator output, parent artifact, and hashes even when a proposal fails.
5. Replay the accepted path with `$replay-verify`; use `$amplitude-validation` for an independent physics check.

Run the public demonstration with:

```bash
python skills/autobcjfind-exact-search/scripts/run_demo.py
```

## Invariants

- Never treat model prose, floating-point agreement, or a successful process exit as proof of exactness.
- Keep discovery artifacts separate from replay certificates.
- Do not overwrite prior artifacts; connect iterations through parent identifiers.
- Stop a branch when an exact obstruction persists after the admissible proposal space is exhausted.
- Prefer a smaller certified claim over an unverified larger one.

Read `references/paper-map.md` when translating an execution result into the terminology of the accompanying paper.
