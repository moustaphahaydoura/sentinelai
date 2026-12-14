# SentinelAI — Intelligent Network Defense

**Detect. Explain. Investigate. Respond.**

SentinelAI is an offline network intrusion detection console for a simulated university network. It scores recorded UNSW-NB15 flows, explains model decisions, and lets analysts investigate and document incidents.

**Team** Alaa Mansour · Moustafa Haydoura · Wassim Fawaz · Asmaa Al Ali

**Supervisor** Dr. Mohammad Kobaissi

## Run the demo

Use **64-bit Python 3.12**, **Node.js 22.18 or newer** and PowerShell. Keep Python
3.12 for the pinned NumPy and scikit-learn model environment. From the repository root:

```powershell
.\launch.ps1 -Setup  # first run installs dependencies and builds the frontend
.\launch.ps1         # subsequent runs work offline
```

Open [SentinelAI on localhost](http://127.0.0.1:8000/) and select **Demo mode**. The saved model release and replay rows load at startup. The demo uses synthetic device assignments and replay timestamps. Quarantine changes the simulation and the incident timeline.

Setup needs internet access to install the pinned Python and npm packages. Once
setup succeeds, the launcher, model inference, charts, assistant, notes and reports
work offline. The frontend uses system fonts and bundled assets. Node is needed
for setup/development, not for subsequent launches. Use `./launch.ps1 -Port 8765`
if port 8000 is busy, then open the matching localhost port. Stop with Ctrl+C.

The launcher selects Python 3.12 through `py -3.12` or a matching `python` on PATH.
If it reports a wrong existing virtual environment, rename `.venv`, install Python
3.12, and rerun setup. If PowerShell blocks scripts, run this trusted local script
according to your university's execution policy. Do not disable machine security
settings. Run one server process/worker bound to loopback.

On macOS or Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-runtime.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Console features

### Controlled experimental engine

**Original V1 remains the startup and Reset default.** The **Detection engine**
selector adds **Optimized RF31 · experimental**, an offline integration of the
frozen final-selection candidate. Stop an active/paused replay before changing
the engine, mode or optional queues. Changing these settings starts a fresh run;
stored incidents remain in history. **Return to V1** provides rollback when a
replay is stopped. Reset restores V1, Balanced mode and disabled optional queues.

RF31 uses the exact frozen preprocessing, 31 alert features, regularized
200-tree forest and saved mode cutoffs. Selecting it initially chooses Low false
alarms (RF cutoff **0.74225**). RF alone creates immediate attack alerts. Optional
**RF score review** and **Service IF investigation** create separate, exclusive
investigation cases; neither changes immediate false-alarm/miss counts. Both are
disabled initially. Service IF ranks unusualness against frozen normal reference
distributions, with service-specific contexts and global fallback. Its rank is
not an attack probability. Service IF requires the original 40-feature union,
including timing fields; alert-only inference needs 31 features.

To demonstrate all channels, select RF31, Low false alarms, enable both queues,
choose **Experimental queue walkthrough**, then start replay. Its six selected
development/calibration examples deliberately include normal and attack cases in
each channel. They illustrate correct and incorrect decisions; they do not
estimate accuracy or establish independent validation. The original seven
replay/challenge scenarios remain available. RF31 was trained with all families,
so the V1 held-out-Fuzzers example is not an RF31 unseen-family test.

Both available engines score identical replay flows in the same order and mode.
Only the selected engine creates incidents. Each incident preserves its engine,
version, thresholds, queue settings and feature evidence. SHAP uses that recorded
RF even after switching engines. The experimental artifact has no normal
percentile bands; V1 bands are not attached to its explanations. CSV/PDF exports
and the local assistant retain this provenance.

The AI Laboratory adds the actual saved grouped-development comparison,
confusion matrices, conditional confidence intervals and an alert-budget explorer.
These compare procedures refitted inside the study's folds, rather than directly
evaluating final deployed weights. The explorer browses saved calibration-frozen
points and never modifies replay thresholds. V1 historical-test results remain
separately labelled. No optimized historical-test or independent-validation result
is claimed, and no real network monitoring or protection is implemented.

The exact frozen runtime bundle and original-wrapper parity export are now
included through a two-file Git allowlist, together with all required manifests,
metadata and runtime source. A fresh checkout needs no dataset, research cache,
old virtual environment or separately copied model. The artifact hashes and
relative package inventory are in [submission/runtime-manifest.json](submission/runtime-manifest.json).
Integrity is checked before deserialization using repository-relative paths.
The documented 2026-12-14 metadata migration preserves model bytes and results;
original freeze fingerprints remain recorded for historical comparison. V1 remains the startup
default. If experimental files are missing or invalid, its option is unavailable.
The application does not import XGBoost or training modules.

Use [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for portable installation, runtime
verification, research dependencies, checkpoint archives and safe regeneration.
Historical reports describe the files available at their original verification
stage; the submission package supersedes their old manual-artifact-copy steps.

See the [integration report](reports/experimental-integration-2026-12-07/REPORT.md)
for changes, tests, screenshots and limitations, and the preserved
[model-selection report](reports/final-selection-2026-12-07/REPORT.md) for the exact
feature schema, parameters, thresholds and hashes.

### Existing console workflows

- **Command Center:** actual replay counters, cumulative decision chart, priority
  distribution, latest-event timeline and same-flow TTL/hybrid comparison.
- **Network Map:** five synthetic campus devices, flow totals, unresolved incident
  counts, highest active priority and explicit simulated quarantine markers.
  Device queries are filtered on the server by replay run and endpoint.
- **Threat Investigation:** thresholds captured at detection, signed TreeSHAP
  contributions, baseline-plus-effects readout, normal training reference bands,
  forward status transitions, analyst notes and a timestamped audit trail.
- **Reports & History:** exact `SA-00042` lookup, text/scenario search, status,
  severity, decision, device, current-run and inclusive timestamp filters. Date
  inputs use local time and the API receives timezone-aware timestamps. Pagination
  includes totals from a consistent SQLite read. CSV exports use the same filters.
- **AI Laboratory:** saved partition/mode/detector metrics, confusion matrices,
  precision–recall curves, validation-only threshold exploration, global SHAP,
  held-out-family results and an evidence-based calibration/model card.
- **Recovery and accessibility:** cancellable requests, loading placeholders,
  useful errors/retry actions, stream reconnect with HTTP snapshot fallback,
  keyboard focus, reduced-motion support, mobile navigation and reloadable incident
  links. The offline assistant uses local evidence templates; it is not an LLM.

### Severity and simulated response

| Analyst priority | Evidence policy |
| --- | --- |
| Critical | Supervised attack and anomaly cutoffs both crossed |
| High | Supervised attack cutoff crossed without an anomaly alert |
| Medium | Anomaly cutoff crossed without a supervised alert |
| Low | Review-band decision without either alert cutoff crossing |

This is a transparent **triage policy**, not a learned risk score, a calibrated
attack probability or confirmation of compromise. It uses detector evidence only,
not benchmark labels. It leaves v1 predictions and research metrics unchanged.
The map shows the highest priority among each device's unresolved incidents.

Status advances through Open → Acknowledged → Investigating → Resolved. Save an
analyst note to record evidence or a disposition. **Simulate quarantine** and
**Release simulated quarantine** require explicit confirmation and record actions
on all existing incidents for that run/device. New incidents record an existing
quarantine marker. Replay continues scoring: these actions do not touch packets,
the Windows firewall, services, network adapters or real endpoints. Resolving an
incident does not implicitly release its device marker.

## Results

- On the official test set, the reference Random Forest had a **26.84% false-positive rate** and **98.67% recall**. The TTL rule had a **51.83% false-positive rate** and **99.81% recall**.
- There were **8,542** test flows with feature-identical records in the official training partition. After exclusion, the stricter test contains **73,790** flows. The v1 hybrid reached **9.47% FPR** and **91.26% recall** in Low false alarms mode on this subset.
- In the held-out Fuzzers fold, anomaly detection added **69 detections** and **944 false alerts** over the supervised detector. Demo mode includes an explicitly selected example of that disagreement.

## Reproduce

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv\Scripts\python.exe download_data.py
.venv\Scripts\python.exe -m src.sentinel_experiments
.venv\Scripts\python.exe -m src.sentinel_calibration
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m src.sentinel_benchmark
```

To open notebooks, install Jupyter separately into the research environment.
Raw CSVs are not bundled. The runtime needs only the existing model/replay files.
`requirements.txt` now delegates to the pinned runtime rather than the obsolete
Streamlit dependency list. Training/reproduction scripts write model/results
artifacts: use a separate checkout to experiment without replacing the release.

## Verify the application

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_sentinel.py tests/test_workflows.py
Push-Location frontend
npm.cmd test
npm.cmd run build
Pop-Location
# In another terminal, with launch.ps1 running:
.venv\Scripts\python.exe -m src.sentinel_release_check
# For an alternate port:
.venv\Scripts\python.exe -m src.sentinel_release_check --url http://127.0.0.1:8765
```

The HTTP/WebSocket rehearsal runs all seven scenarios, checks actual inference,
SHAP additivity, response steps, notes, quarantine release, filtered exports and
challenge reveals. It writes `reports/application-verification.json` and refreshes
the two sample PDFs in `defense/backup/`. It adds demonstration incidents and ends
with a replay reset. It does not rewrite saved research evaluation results.
Build before running API tests; avoid rebuilding `dist/` while serving it.

The runtime checks above need only the application environment. The portable
submission check does not fit models or require datasets:

```powershell
.venv\Scripts\python.exe tools/verify_submission.py --output runtime/submission-check.json
```

For the full research tests and parity against the original research wrapper,
create a separate environment (Python 3.12):

```powershell
py -3.12 -m venv .venv-research
.venv-research\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv-research\Scripts\python.exe -m pytest -q tests
.venv-research\Scripts\python.exe tools/verify_submission.py --research-parity
```

On macOS/Linux use `python3.12` and `.venv-research/bin/python`. Historical
phase-preservation auditors in the reports require their original checkpoint
state; they are not the current submission verifier. See the portable guide
before restoring checkpoints or intentionally regenerating research.

See [audit, change inventory and test results](IMPROVEMENTS.md) for the completed
improvement stages, security review and verification limits.

## API and local storage

Existing endpoints remain compatible. `/api/incidents` still returns a list;
`/api/incidents/page` additionally returns `items`, `statistics`, `limit`, `offset`.
Both accept `q`, `status`, `severity`, `decision`, `device`, `run`, `start`, `end`,
`limit` (1–150) and nonnegative `offset`. CSV accepts the same filters and exports
all matching rows. `start`/`end` require an ISO timestamp with timezone.

`POST /api/replay` additionally accepts `engine` (`v1` or `experimental`),
`review` and `service_investigation` (strict JSON booleans). Configure these when
stopped or specify them with a new start. Changes during an active/paused replay
return 409. `GET /api/evaluation/experimental` supplies the integrity-checked
saved development comparison and fixed budget points. The existing
`/api/evaluation` and `/api/model-card` retain their V1 research scope.

`POST /api/incidents/{id}/notes` accepts `{"text":"Reviewed evidence"}` (2–1500
characters). `POST`/`DELETE /api/incidents/{id}/quarantine` require the JSON boolean
`{"confirmed":true}`. `GET /api/model-card` returns release/calibration disclosures.
Unknown command/filter fields and invalid transitions return 422/409; temporary
SQLite failures return a retryable 503. CSV text is protected against spreadsheet
formula interpretation. Mutations and WebSockets reject foreign origins; browser
security headers protect the local console. These controls do not provide user
authentication or make the application suitable for public hosting.

SQLite lives in `runtime/history.sqlite3`, with WAL journaling, foreign keys,
transactional updates, busy timeout and query indexes. Stop the server before
backing up the **entire runtime directory**. `SENTINEL_DB` can select a different
database path. Restarting/resetting retains historical incidents and audit trails;
current replay counters start fresh. The existing schema needs no destructive
migration. Only load trusted packaged joblib files: checksums establish integrity,
not authenticity against an attacker who can replace the manifest too.

For training, place the official CSVs in `data/raw/` with the downloader. If the mirror is unavailable, retrieve the train and test partitions from UNSW Canberra and verify the checksums. Follow the dataset's academic-use terms. Stop the console before regenerating model artifacts. [UNSW Canberra dataset and terms](https://research.unsw.edu.au/projects/unsw-nb15-dataset)

## Combined research views

The AI Laboratory retains both contributors' panels. `#lab` and the legacy
`#research` shortcut open the same Laboratory; incident links such as
`#investigate/42` continue to work. Viewing either study never changes the engine.

| Evidence | Scope | Application behavior |
| --- | --- | --- |
| RF31 comparison (`/api/evaluation/experimental`) | Frozen grouped development cross-validation; V1, retuned RF and RF31 procedures | Existing engine selector enables the exact experimental RF31 bundle; V1 remains default |
| Uncertainty study (`/api/research`) | Its own grouped fitting/calibration/selection and historical feature-disjoint test results; calibration, family exclusions, review and drift | Read-only saved results and selected triage examples; no new runtime detector |
| NetFlow v3 (`reports/netflow-v3/`) | Different flow schema, chronological splits and cross-domain pilot | Preserved research source/evidence, separate from the deployed UNSW feature extractor |

Results across these rows are not a matched comparison. NetFlow findings do not
independently validate the RF31 artifact. The uncertainty panel's Next flow button
cycles selected saved examples; it does not start the Command Center replay.
Research errors have retry states; a missing study leaves both detectors available.

## NetFlow v3 research

The NetFlow v3 pilot trains on chronological NF-UNSW-NB15-v3 flows and evaluates CIC2018 and ToN-IoT as separate network domains. It compares UNSW-only training with training on UNSW plus BoT-IoT, including a held-out attack family and an unlabeled adaptation experiment. [Dataset strategy and reproduction](docs/netflow-v3.md) · [Pilot evidence](reports/netflow-v3/pilot.json)

## Uncertainty-aware IDS research

Open the **Evaluation lab** to compare calibrated models, inspect the nine held-out-family experiments and replay selected triage cases with TreeSHAP. The research pipeline audits historical false positives and measures how review, detector fusion and network shift affect alerts. [Methods and reproduction](docs/robust-ids.md) · [Literature review](docs/ids-literature.md) · [Experimental results](reports/robust-ids/)

## Project structure

- The research notebooks cover data exploration, model training, benchmark evaluation, and held-out-family experiments. [Notebooks](notebooks/) · [Evaluation reports](reports/)
- [SentinelAI notebook](notebooks/04_sentinelai_evaluation.ipynb), [training code](src/sentinel_experiments.py), [model release](models/sentinel-v1/) and [results](reports/sentinel-v1/) expose the experiments and deployment artifacts.
- [Backend](app/main.py), [frontend](frontend/src/) and [tests](tests/) implement and verify the five console pages, replay, investigations and local exports.
- [Defense pack](defense/) includes the report, architecture and data flow diagrams, PowerPoint, study guide, jury questions, cheat sheet, demo script, screenshots and sample incident PDFs.

This is a single-process, loopback-only research demonstrator. Reset starts a new replay run and retains prior incidents in SQLite. Use the packaged model files from the project release.
