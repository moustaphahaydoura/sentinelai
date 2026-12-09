# Targeted RF, XGBoost and Isolation Forest research

> Portable setup, required archives and safe regeneration order: [REPRODUCIBILITY.md](../REPRODUCIBILITY.md). These notes describe the completed historical study. Do not resume an old phase against the integrated application; use the separate study procedure in that guide.

This experiment extends the preserved V1 and V2 research. It changes no deployed
model, website, database or launch script and needs no new dependency. The pinned
research environment already includes scikit-learn 1.6.1, XGBoost 2.1.4 and SHAP.

From the repository root after the portable research setup:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLCONFIGDIR=Join-Path (Get-Location) '.mpl-cache'
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
& .venv-research\Scripts\python.exe -u -m research.optimize --phase develop --jobs 2
& .venv-research\Scripts\python.exe -u -m research.optimize --phase diagnostics
& .venv-research\Scripts\python.exe -u -m research.optimize --phase timing
& .venv-research\Scripts\python.exe -u -m research.optimize --phase report
```

`--phase all` runs these sequentially; `register` performs integrity/recipe checks.
Completed fitting/score stages resume from checkpoints. Core source, grids and
selection rules are hashed before search. Changed learning code requires a new
versioned run, preserving unsuccessful results.

Evidence goes to `reports/targeted-opt-2026-12-07/`. Large models, nested split
memberships and score caches go to `data/processed/targeted-opt-2026-12-07/`,
already Git-ignored. Original V1/V2 files are hash-protected inputs. Nested models
are discarded after saving their scores; selected outer models are retained.
Only fold 0 ablation models are retained for timing, avoiding redundant files.

## Parameter and threshold selection

Reuse the exact 107,740-row deduplicated training order and five outer grouped
folds from the fixed baseline protocol. Inside each outer fitting role, three
family-stratified grouped folds reserve their own 20% calibration groups. Fit
each candidate on inner fitting groups, choose thresholds on inner calibration
groups, and rank using inner validation groups. None of the outer tuning or
evaluation groups enter that search. Select highest pooled recall under 3% FPR;
ties prefer lower FPR then registered grid order. If no candidate is feasible,
report failure and choose the lowest-FPR exploratory option.

Refit selected parameters on the original outer fitting role. Calibrate operating
thresholds only on its reserved tuning role, then score its outer evaluation.
Low calibration uses the same V2 2.5% FPR margin; Balanced maximizes calibration
F1; Maximum uses 18%. RF and XGBoost share all memberships and V1 preprocessing,
including rare-category pooling. XGBoost uses fixed tree counts, CPU hist and no
outer-fold early stopping. Family weights are allowed only as training sample
weights, never input features. This is a bounded search, not an exhaustive one.

Original IF and optimized IF use only normal fitting rows. Separate IF selections
target standalone recall and conditional complementarity to baseline RF inside
the fitting-only search. Protocol/service IFs use sufficiently supported normal
contexts with global fallback. Empirical normal-score ranks are calibrated only
on normal calibration rows, separately per supported context; they are not attack
probabilities. Raw `score_samples` is used, so changing contamination would only
change an unused offset and is intentionally not searched.

## Diagnostics and comparison limits

Six disjoint feature groups cover all 40 inputs: TTL, recent connection counts,
volume/windows, timing/rates, protocol/service/state, and application flags.
Fixed baseline-RF drop-group experiments plus TTL-only isolate feature reliance.
They retain the original grouping protocol, so reduced-feature peer collisions
are explicitly recorded rather than presented as independent examples. Group
permutation preserves within-group tuples but can break relationships between
groups; it is a stress diagnostic, not a plausible network intervention. Small
TreeSHAP error/control samples are descriptive explanations, not causal evidence.

All family results are slices of binary attack detection, not family classifiers.
Investigation queue catches do not erase immediate missed attacks. Matched-rate
tables interpolate frozen-policy frontiers as expected random mixtures; they are
not measured integer confusions or deployable thresholds. Inner-reference
matched policies also report actual outer rates, which need not match exactly.

No historical testing rows or cached historical predictions enter analytics,
tuning, model selection or evaluation in this phase. Old files may be read only
as opaque bytes for preservation hashing. The prior 54.40% historical Fuzzer
recall is contextual; this phase cannot claim an improvement to that number.
The development benchmark has already informed prior research, so its repeated
use does not create a new confirmatory estimate. Independent time/site data and
an operational alert budget remain necessary before integration.

## Regression tests

```powershell
& .venv-research\Scripts\python.exe -m pytest -q tests/test_optimization.py tests/test_v2_policy.py tests/test_baseline_protocol.py tests/test_sentinel.py tests/test_workflows.py
```

New tests cover preprocessing parity, feature groups, nested group exclusion,
target exclusion, normal-only IF fitting, unknown-context fallback, calibration
scope, operating constraints and the training-only dataset-loader boundary.
Existing model, API and application workflow tests use temporary databases.
