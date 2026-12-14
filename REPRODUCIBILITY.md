# Portable installation and research reproduction

All commands start at the repository root. Use 64-bit Python 3.12 and Node.js
22.18 or newer. Git stores the source, production frontend, V1 models and the
two exact RF31 exports. No dataset, research cache, old virtual environment,
SQLite database or files from another checkout are needed to run both engines.

## Install and verify the application

On Windows, install Python 3.12 so either `py -3.12` or `python` on PATH selects
it. Confirm with `py -3.12 --version` or `python --version`. Then:

```powershell
.\launch.ps1 -Setup
```

Open http://127.0.0.1:8000/. Stop with Ctrl+C. Subsequent launches use
`.\launch.ps1` and work offline. Setup installs `requirements-runtime.txt`, runs
`npm ci` against the lockfile and builds the frontend; first setup needs package
registry access. The checked-in production assets also support an installation
without Node after Python dependencies have been prepared:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
.\launch.ps1
```

If `py` is unavailable, use a Python 3.12 `python` command to create the venv.
On macOS/Linux use `python3.12 -m venv .venv`, `.venv/bin/python -m pip install
-r requirements-runtime.txt`, then `.venv/bin/python -m uvicorn app.main:app
--host 127.0.0.1 --port 8000`. The shipped frontend can be served directly;
`npm ci` and `npm run build` in `frontend/` rebuild it when needed.

Verify the package without training or downloading a dataset:

```powershell
.venv\Scripts\python.exe tools/verify_submission.py --files-only
.venv\Scripts\python.exe tools/verify_submission.py --output runtime/submission-check.json
```

The second command uses a temporary isolated database, checks V1 startup and
RF31 availability, all three modes/four queue configurations, SHAP reconstruction,
the development-evidence endpoint, the six-flow queue walkthrough and Reset.
It leaves normal incident history alone. It is a runtime contract check, not
an additional ML evaluation. The manifest lists every required model/metadata
file with a relative path and SHA-256. The freeze JSONs now use repository-relative
paths. Their original times and fingerprints remain recorded; the 2026-12-14
portability migration updates metadata/source checksums without changing models,
thresholds or measured results. See `submission/PORTABILITY.md`.

For a machine with no package registry connection, prepare a wheelhouse on a
matching Python 3.12/OS/architecture machine using `python -m pip download
--only-binary=:all: -r requirements-runtime.txt -d wheelhouse`. Transfer it outside
Git and install with `python -m pip install --no-index --find-links wheelhouse
-r requirements-runtime.txt`. Use the shipped frontend or prepare the locked npm
dependencies separately. Virtual environments themselves are not portable archives.

## Research dependencies and tests

Create a separate environment; do not change the working application environment:

```powershell
py -3.12 -m venv .venv-research
.venv-research\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv-research\Scripts\python.exe -m pytest -q tests
.venv-research\Scripts\python.exe tools/verify_submission.py --research-parity --output runtime/research-parity.json
```

On macOS/Linux substitute `.venv-research/bin/python`. `requirements-lock.txt`
adds XGBoost for the historical research modules and original-wrapper parity tests.
The application does not import those training modules. The parent research
export is packaged only for verification; the website uses `runtime_bundle.joblib`.

## Inspect saved research without fitting

The reports for baseline V1, experimental V2, targeted optimization and final
selection are retained under `reports/`. Their protocols, fixed memberships'
semantic digests, source hashes, metrics, family slices and confidence intervals
are the completed historical evidence. Reading them requires no training data.
The website comparison reads the saved final development results; it does not
recompute accuracy or tune thresholds on requests. Historical test results remain
historically exposed; none is independent validation.

Large checkpoints are deliberately separate. `submission/research-archive.json`
records the optional archive's exact filename, size, SHA-256 and scope. Its
`ARCHIVE_CONTENTS.json` supplies relative file hashes. The archive preserves
pre-packaging source/documents/evidence and the following ignored cache trees:

| Tree in archive | Purpose |
| --- | --- |
| `data/processed/baseline-v1-2026-12-07/` | Cleaned partitions, original row order, `memberships.joblib`, fold scores and V1 replicas |
| `data/processed/experimental-v2-2026-12-07/` | OOF base/fusion scores, models, policies and final V2 candidate |
| `data/processed/targeted-opt-2026-12-07/` | Inner split memberships, candidate scores, ablations and selected IF/RF models |
| `data/processed/final-selection-2026-12-07/` | Seed/fold decisions, inner selections, projection-group sensitivity and final exports |

The two small final exports needed by the submission are already in Git. The
rest of this archive is optional for normal startup and requires separate local
delivery; it is not embedded in Git or automatically downloaded. Keep the archive
beside its checksum file. Extract into a separate `study-archive/` folder, verify
the relative file hashes, and inspect copies. Never extract it over the working
application or edit a frozen manifest to make a changed file pass verification.

Raw CSVs are excluded from both Git and this checkpoint archive. For cache-based
row audits or regeneration obtain them with `python download_data.py` or the
publisher's files, then verify these SHA-256 values before use:

| File | Rows | SHA-256 |
| --- | --- | --- |
| `UNSW_NB15_training-set.csv` | 175341 | `bec7dd5ec88dc2a0ccc7a07879d338395ed7421750f675fd0339e07dfe0648fa` |
| `UNSW_NB15_testing-set.csv` | 82332 | `734fe6642edf758f7c94d7d9149426b49d202fe8e7bf0bef47392489c3c0a559` |

The downloader's MD5 warning alone is not a substitute for the study's SHA-256
checks. Existing research loaders reject different data. Large joblib/npz caches
can include derived benchmark rows and are not part of the runtime distribution.

## Regeneration is a separate, opt-in workflow

No training command is part of installation or submission verification. The
commands below document the historical pipeline; they were not executed during
submission packaging. Regeneration takes substantial time and writes new study
outputs. Timing and serialized artifact hashes need not match a historical host.

Use a new, disposable clone and the research environment above. Before running
anything, move the four historical generated report directories in the table's
run names out of that clone into a sibling evidence backup. Move the corresponding
`data/processed/` directories out too, including the two packaged final exports.
Keep `models/`, `reports/sentinel-v1/`, source and original evidence in the original
submission untouched. This leaves fresh output locations in the disposable copy
and prevents the old phase-preservation guards from comparing integrated source
with an earlier application state. Acquire and hash-check the CSVs there.

Only in that disposable research copy, and only when retraining is intended:

```powershell
.venv-research\Scripts\python.exe -u -m research.baseline --phase all
.venv-research\Scripts\python.exe -u -m research.v2 --phase all --jobs 2
.venv-research\Scripts\python.exe -u -m research.optimize --phase all --jobs 2
.venv-research\Scripts\python.exe -u -m research.final_selection --phase develop --jobs 2
.venv-research\Scripts\python.exe -u -m research.final_selection --phase sensitivity --jobs 2
.venv-research\Scripts\python.exe -u -m research.final_selection --phase freeze
.venv-research\Scripts\python.exe -m pytest -q tests --junitxml=reports/final-selection-2026-12-07/regression_tests.xml
.venv-research\Scripts\python.exe -u -m research.final_selection --phase report
```

Run the stages in order: V2 depends on baseline memberships; targeted optimization
depends on V2 fold bundles; final selection reuses those fixed roles and fitting-only
caches. Historical `protected_files.json` snapshots and absolute-path freeze
records describe their original phase. They are not current-tree or relocation
checks and must not be rewritten. Resuming an old archived run requires its exact
phase state; restoring only selected caches into the integrated application is
not a supported shortcut. A fresh study produces its own preservation snapshots.
Do not replace the submission's pinned exports with regenerated files.

Future regeneration does not restore an untouched independent test population.
Keep threshold/model selection on grouped development roles, report unsuccessful
experiments and preserve historical-test access disclosures. No new independent
validation or live-network protection is claimed by this package.

## Combined application's additional saved research

Both Laboratory endpoints run with `requirements-runtime.txt`; the uncertainty
viewer reads the packaged JSON reports and does not import LightGBM, XGBoost or
training modules. All original research files remain preserved. The additional
views do not change RF31 preprocessing, thresholds, calibration or evaluation.

For an explicitly authorized future reproduction of the teammate studies, use
separate disposable checkouts/environments and their guides: `docs/robust-ids.md`
and `docs/netflow-v3.md`. Their optional `requirements-robust-ids.txt` and
`requirements-netflow-v3.txt` are separate from the frozen RF31 research lock.
In particular, the uncertainty study pins XGBoost 3.0.2 while the original RF31
research environment pins 2.1.4; do not upgrade one environment over the other.
The NetFlow archive/schema and its acquisition workflow are not prerequisites
for application startup. Integration tests exercise small synthetic invariants
and packaged evidence without downloading datasets or rerunning studies.
