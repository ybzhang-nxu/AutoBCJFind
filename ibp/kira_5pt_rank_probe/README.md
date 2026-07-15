# Kira five-point same-D scalar rank probe

This project asks the pinned local Kira 3.1 installation to discover masters
for the massless one-loop adjacent five-propagator family.  The acceptance
policy in `profiles.yaml` intentionally contains neither an expected rank nor
an expected master list.  A second, deeper seed profile and a third profile
using Kira integral ordering 2 are sealed stability checks.

Run from the repository root:

```sh
.venv/bin/python scripts/run_kira_5pt_rank_probe.py
.venv/bin/python scripts/run_kira_5pt_rank_probe.py --verify-only
```

The run writes raw inputs and Kira outputs below
`artifacts/ibp/kira_5pt_rank_probe/runs/`, a content-addressed dependency DAG,
`artifacts/certificates/KiraFivePointSameDRankCertificate.json`, and
`artifacts/kira_5pt_rank_bundle.json`.

Scientific boundary: this is a same-`D_loop` scalar-family master-rank probe.
It does not run a dimension recurrence, does not prove that the unshifted
pentagon may be replaced by `P5_Dplus2`, and does not publish an
overcomplete-to-canonical reduction map.
