# Final experimental architecture selection

> Portable setup, required archives and safe regeneration order: [REPRODUCIBILITY.md](../REPRODUCIBILITY.md). These notes describe the completed historical study. Do not resume an old phase against the integrated application; use the separate study procedure in that guide.

This stage preserves all previous artifacts and changes no deployed model,
website, database or Windows launcher. It uses the existing pinned research
environment; no additional package is required.

From the repository root after the portable research setup:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLCONFIGDIR=Join-Path (Get-Location) '.mpl-cache'
$env:OMP_NUM_THREADS='4'
$env:OPENBLAS_NUM_THREADS='4'
& .venv-research\Scripts\python.exe -u -m research.final_selection --phase develop --jobs 2
& .venv-research\Scripts\python.exe -u -m research.final_selection --phase sensitivity --jobs 2
& .venv-research\Scripts\python.exe -u -m research.final_selection --phase freeze
& .venv-research\Scripts\python.exe -m pytest -q tests --junitxml=reports/final-selection-2026-12-07/regression_tests.xml
& .venv-research\Scripts\python.exe -u -m research.final_selection --phase report
```

`--phase all` runs the research stages sequentially; run pytest separately to
provide the regression evidence required for readiness. `register` checks integrity and
freezes the learning recipe. Checkpoints resume completed fits; changed core
source requires a new versioned experiment. Results are isolated under
`reports/final-selection-2026-12-07/`; models, memberships and predictions are
under Git-ignored `data/processed/final-selection-2026-12-07/`.

## Nested selection and comparison

The primary comparison retains the exact 107,740-row training order, original
five outer grouped folds and original fit/tune/evaluation roles. Estimator seeds
42, 1729 and 2026 repeat the entire feature/parameter selection procedure. The
partitions remain fixed to isolate estimator randomness; they are not three
independent datasets or new temporal/site splits.

Inside each fitting role, three grouped folds have disjoint fitting,
calibration and validation groups. The registered choices are all 40 inputs or
the 31 retained inputs, each with the original RF or the leading leaf2 RF.
Fit preprocessing/estimators only on inner fitting rows. Inner calibration
sets Low thresholds at 2.5% normal FPR; inner validation ranks configurations by
recall under 3% pooled FPR, then lower FPR, fewer features and registered order.
No outer tuning/evaluation rows choose features or parameters. A separate
no-timing-only procedure selects RF parameters from the two 31-input choices.

Refit selected choices on outer fitting rows. Only outer tuning rows set Low,
Balanced and Maximum thresholds and fixed matched-rate ladders. Outer evaluation
measures them. RF original/V1 refer to their unchanged recipes fitted on each
fold's fitting role, not the globally deployed weights (which would have seen
some evaluation groups). Seed 42 comparator confusions reproduce prior evidence.
Prior fitting-only caches are reused read-only only when rows, parameters and
seed match; origins/hashes are recorded.

The separate sensitivity run groups by the 31 retained input features before
splitting. All comparators are refit and all nested choices repeated under that
coarser grouping. It detects optimistic projection overlap while preserving the
original benchmark. It has one estimator seed, 42, and is reported separately;
its rows are not pooled with the primary comparison.

Two hundred paired bootstrap replicates resample groups jointly across model
seeds and resample the three estimator seeds. This preserves cross-seed row
dependence rather than treating 3N rows as independent. Absolute and paired-delta
intervals, all fold/seed confusions and per-family recall intervals are reported.
They condition on the fitted models/candidate selection and repeated development
benchmark; they do not cover full retraining, adaptive research or new sites.
Per-family intervals are not simultaneous confidence guarantees.

Matched-FPR tables interpolate tuning-frozen policy ladders as expected random
mixtures. They are not measured integer confusion matrices or deployment cutoffs.
Original mode-only baselines have sparse ladders; retuned RF is the stronger
comparison. All family results are binary detection slices, not family classifiers.

## Investigation and workload

Compare global IF, service-specific IF and near-threshold RF review after
excluding immediate alerts. Normal-only queue calibration budgets are 0.1%, 0.25%,
0.5% and 1% of all tuning normals. A separate 0.5% total-case calibration budget
compares analyst case volume using only the score distribution. Ties never exceed
the calibration quota; actual evaluation rates may differ.

Service IF fits normal fitting rows only; supported services require 400 normal
fit rows, at most 8 contexts. Empirical normal calibration ranks require 100 rows
per context, otherwise global fallback. These are not attack probabilities.
Report recovery of RF misses, benign workload, precision, enrichment versus
random RF nonalerts, overlap with RF review and unique additional IF cases.
Queue catches never erase immediate missed attacks. Analyst minutes/case and
low-prevalence projections, if shown, are explicit assumptions, not observed SOC
performance. Known-family anomaly performance does not prove zero-day detection.

## Freeze and integration boundary

The registered development selection rule compares the feature-selected RF,
no-timing RF, retuned RF and V2 conditional pipeline. It requires Low FPR≤3% in
every estimator seed, no mean recall regression versus retuned RF and no mean
family recall drop>2 percentage points for support≥100. Rank eligible procedures
by mean recall then FPR and simplicity. The sensitivity result informs the final
readiness recommendation; it is not used to retune the registered procedures.

Final fitting uses the original 86,115 fit / 21,625 tuning roles. Features and RF
parameters are chosen by grouped inner CV inside final fitting only. The final
tuning role calibrates modes and queues; its metrics are not a fresh performance
estimate. Freeze the exact model, selected feature list, parameters, thresholds,
normal references, configuration and core-source hashes. The freeze must verify
before any future independent evaluation; it does not turn exposed data into
independent validation.

`ExperimentalDetector` is an offline typed wrapper. Alert-only scalar RF can use
its selected 31 inputs. Enabling service IF requires its behavioral inputs too,
including timing; the union can be all 40 inputs. Missing/nonfinite required fields
are rejected rather than zero-filled. Review and service investigation are
disabled by default, channels are exclusive, and no automatic response is
implemented. This artifact is not a drop-in overwrite of the existing release.
The website's current metrics, models and simulated actions remain unchanged.

No historical testing rows or predictions enter selection/evaluation. Old files
are read as opaque bytes for preservation hashing only. Public independent
captures are assessed for provenance and feature/extraction compatibility; no
independent-validation claim is made without compatible data actually evaluated.

The inference-only `runtime_bundle.joblib` and `final_runtime.py` avoid research
training imports and XGBoost. `runtime_freeze.json` covers that export and the
parent research freeze. The report stage checks parity in the existing `.venv`
application environment. It can resume a pending smoke check without overwriting
an existing frozen artifact. If regression evidence is absent, report readiness
remains false until tests are run and the report regenerated.

## Tests

```powershell
& .venv-research\Scripts\python.exe -m pytest -q tests/test_final_selection.py tests/test_optimization.py tests/test_v2_policy.py tests/test_baseline_protocol.py tests/test_sentinel.py tests/test_workflows.py
```

New checks cover selection boundaries, seeds, feature exclusion, queue ties and
quotas, paired bootstrap dependence, serialized schema validation and exclusive
channels. Final release checks also round-trip actual fitted artifacts in all
modes. Existing API/workflow tests use isolated temporary databases.
