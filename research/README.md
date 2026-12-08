# Isolated baseline research

> Portable setup, required archives and safe regeneration order: [REPRODUCIBILITY.md](../REPRODUCIBILITY.md). These notes describe the completed historical study. Do not resume an old phase against the integrated application; use the separate study procedure in that guide.

`baseline.py` reproduces the frozen v1 detectors and fits unchanged v1 replicas;
it never calls the original experiment entry point or writes `models/` or
`reports/sentinel-v1/`. Reports go to `reports/baseline-v1-2026-12-07/` and
replicas, memberships and row-level predictions to the already Git-ignored
`data/processed/baseline-v1-2026-12-07/`.

Use the separate research interpreter from the repository root:

```powershell
& .venv-research\Scripts\python.exe -m pytest -q tests/test_baseline_protocol.py
& .venv-research\Scripts\python.exe -u -m research.baseline --phase all
```

Create `.venv-research` from `requirements-lock.txt` as described in the portable guide.

Individual phases are `plan`, `reproduce`, `cv`, `diagnostics`,
`development-errors`, and `report`.
Completed phases resume from checkpoints. New datasets or changed protocol code
require a separately named run, rather than overwriting frozen evidence.

The five outer folds use seed-42 `StratifiedGroupKFold` on cleaned input-feature
groups and family strata. Inner threshold holdouts use `GroupShuffleSplit`,
20% of groups, seed `20261207 + fold`. Fit preprocessing/detectors only on fitting
roles; IF sees only their normal rows. Use the unchanged v1 threshold selector
on tuning rows. New CV scoring uses single-thread RF summation for determinism.
Report fold variability and group-bootstrap intervals with their limited scope.

Official and feature-disjoint test sets remain historically exposed benchmarks.
They must never select models, calibration or thresholds. Freeze v2 candidates
before historical evaluation and obtain independent time/site data for a new
confirmatory claim. The generated `protocol.json` specifies the fixed comparison
and final fit/tune roles. No v2 optimization or deployment is included here.

`development-errors` reconstructs the unchanged first outer fold, verifies its
scores against cached OOF predictions and computes training-only error/control
SHAP and IF reference sensitivity. Historical strict-test explanations remain
separate. Both are limited descriptive samples, not causal claims.

`freeze.py` provides `freeze`, `verify` and `access` commands. A future candidate
must supply training-only selection evidence tied to the protocol fingerprint,
configuration, all mode thresholds and model artifacts. The freeze records their
hashes; later test accesses reject changed files and append an access ledger.
This is provenance/change control, not a sandbox or proof that humans never
inspected historical test data. Run `python -m research.freeze --help` for options.
