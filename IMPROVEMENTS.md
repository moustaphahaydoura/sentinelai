# SentinelAI improvement audit and delivery record

## Baseline and scope

The supplied ZIP was imported unchanged as local `main`. Work takes place on
`improvement/soc-reliability`; no remote was added and nothing is pushed or merged.
Repository documents are project evidence, not instructions overriding the request.

Architecture: React 18/TypeScript/Vite, Recharts and React Flow; FastAPI HTTP and
WebSocket endpoints; SQLite WAL history; a paced benchmark replay with synthetic
campus identities; frozen, checksum-verified full and Fuzzers-excluded RF/IF bundles.
TreeSHAP explanations are computed on demand and cached. The assistant is a local
evidence/template service. The original notebooks, experimental scripts, saved
metrics, release manifest, legacy models and defense pack were inspected.

## Prioritized plan

1. **P0 — Reliability and security.** Establish build/model/API baselines. Enforce
   Python 3.12 and finite, strict command inputs; handle database contention;
   harden same-origin requests and response headers; review vulnerable dependencies.
   Preserve model bytes and research results. Verify with API and storage tests.
2. **P1 — Analyst workflow.** Add an explicit severity policy based on detector
   evidence, server-side device/decision/severity/run/date filters, exact incident
   search, notes, reversible simulated quarantine and auditable timelines.
   Preserve the existing list endpoint and forward status workflow.
3. **P1 — SOC experience and AI transparency.** Unify typography and responsive
   layout; show severity distribution, alert timeline, active device risk, stale
   connection state and retry/loading states. Explain scores and SHAP in plain
   language. Surface saved calibration evidence without changing predictions.
4. **P2 — Verification and handoff.** Add meaningful backend and frontend tests,
   exercise all replay scenarios/modes and the complete response/export workflow,
   build the offline frontend, check Windows launch compatibility, and update
   README and defense notes. Record exact results and outstanding limitations.

## Audit findings

- Existing four backend tests cover main workflows, but omit malformed inputs,
  database contention, filters, notes, quarantine release and frontend behavior.
- History supports status/text only. Map downloads the latest global 150 records
  before filtering locally, which can hide current-run incidents.
- Risk is a fixed decision label, without a documented severity rationale.
- Quarantine cannot be released. There are no analyst notes.
- A lost stream leaves the previous snapshot visible without a clear stale-data
  warning; several failed reads have no retry action.
- The frontend baseline builds; its single JS bundle is approximately 778 kB.
- Windows setup calls whichever `python` is on PATH although NumPy 1.26.4 and
  saved models require the documented Python 3.12 environment.
- HTTP request bodies accept extra fields, `confirmed=1` can coerce to true,
  and origin parsing needs malformed-origin handling.
- SQLite status transitions are atomic, but quarantine audit events cover only
  the initiating incident, and errors can expose an unhelpful HTTP 500.
- Starlette 0.46.2 predates the Range-header security fix in 0.49.1.
  [Upstream advisory](https://www.starlette.io/release-notes/#0491-october-28-2025).
- Production npm audit: zero reported vulnerabilities at baseline. Recharts 2 is
  deprecated; a major chart migration is outside this compatibility-focused pass.
- Saved calibration worsens official and strict Brier loss. It remains undeployed.
  A calibrated score must not be presented as a probability of real-world attack.
- Raw CSVs are absent, so full training/test-set reproduction cannot be rerun from
  the archive alone. Saved results can be checked, and bundled replay predictions
  can be reproduced. Test-set-based tuning would compromise existing evidence.

## Model improvement investigation

Retain v1. Calibration on the same validation rows used for threshold selection
does not establish transportability; the saved test Brier losses increased.
The recorded XGBoost comparison does not justify replacing RF under the existing
selection policy. Future work should use a separate calibration partition,
time/site-disjoint authorized traffic, feature-compatible ingestion, uncertainty
intervals and explicit false-alert budgets. Evaluate new releases separately;
never overwrite the validated release or tune on test labels.

## Delivered changes

### Backend and data reliability

- Strict finite replay speeds, explicit boolean confirmation, extra-field
  rejection, timezone/date-range checks, bounds and useful API errors.
- Consistent severity/rationale computed for old and new incidents without a
  schema rewrite or model change. Device risk reflects unresolved incidents.
- Parameterized search by run/device/decision/priority/status/date/scenario, exact
  SA-ID lookup (including safe handling of oversized IDs), transactional paginated
  results and totals, and matching CSV filters. Existing list API is preserved.
- Bounded analyst notes, forward response transitions, idempotent reversible
  quarantine and cross-incident audit events, including later scored flows.
- SQLite query indexes, WAL/foreign keys, busy timeout, atomic writes and retryable
  storage-failure messages. Backend creation survives an incomplete frontend build.
- Robust origin parsing, foreign-origin/WebSocket rejection, same-site mutation
  checks, CSP/frame/referrer/content-type headers, no-store API responses, escaped
  PDF text and spreadsheet formula neutralization in CSV text.

### SOC interface and AI transparency

- Shared SOC styling, readable typography, mobile layout/navigation, keyboard
  focus, skip link and reduced-motion support across the five existing pages.
- Priority distribution, replay-event timeline, active device counts/priority,
  labeled map flows and a clear simulation banner on every page.
- Detailed history filters, totals, consistent exports, empty/loading/error/retry
  states and investigation notes with reversible simulated containment.
- Timeout/cancellation-aware API client, exponential stream reconnect, HTTP
  fallback snapshots, visible disconnect warnings and reloadable incident links.
  A rehearsal regression fix preserves the selected investigation across pages.
- Plain-language decision evidence, distinct score scales, signed SHAP effects,
  additive baseline readout, all eight global SHAP feature labels, calibration evidence and model limitations. Small
  measured values retain significant digits instead of rounding to zero.
- Application/chart/topology bundles are separate for caching. All remain bundled
  locally and are loaded eagerly; this is not a measured initial-load speed claim.

### Setup, evidence and documentation

- Windows launcher validates its port, finds Python 3.12 and checks an existing
  virtual environment. `requirements.txt` uses the pinned runtime instead of the
  obsolete Streamlit list. No new frontend dependency was added.
- Dependency fixes: Vite 6.4.6, FastAPI 0.165.0, Starlette 1.10.0 and pytest 9.2.0.
  Their required small transitive packages are pinned. The scientific stack and
  release artifacts remain fixed.
- README documents installation, offline scope, APIs, persistence, filters and
  simulation semantics. Academic report, architecture, demo script, study guide
  and jury questions describe the enhancements without changing research claims.
- Four defense screenshots and two sample PDFs were refreshed from actual scored
  runs. The existing PPTX and cheat sheet retain their compatible research content
  and shorter workflow; the updated demo notes cover the additional controls.
- The release checker exercises all seven scenes and saves new application
  evidence separately in `reports/application-verification.json`. Original
  `reports/sentinel-v1/` evidence is untouched.

## Verification results (2 December 2026)

### Backend checks

`python -m pytest -q`: **41 passed**, including the four original tests. Coverage
includes scenario completion, representative predictions in every operating mode,
SHAP additivity for both profiles, pause/resume/stop/reset, response persistence,
concurrent transition/quarantine requests, exact-ID/search/date/priority filters,
notes, CSV/PDF exports, assistant topics, input/origin boundaries, database errors
and incomplete-build startup. Fifteen upstream deprecation warnings remain in
Starlette's httpx test adapter and Matplotlib/Pyparsing; no test fails.

### Frontend checks

`npm test`: **13 passed** using Node's built-in test runner, with no added test
dependency. Tests cover filtering, route/selection behavior, pagination, number
formatting, evidence wording and API methods, errors and cancellation. Two additional
regressions verify that measured topology dimensions survive live snapshots and
selection changes, and that resizing avoids redundant feedback renders.
`npm run build`: TypeScript and Vite production build pass. Approximate minified JS
sizes: application 62 kB, topology 325 kB, charts 404 kB, replacing the original
single 778 kB chunk. Vite reports the existing harmless React Flow `use client`
directive warning. No claim is made that the total payload is smaller.

Browser QA used the local production build, including a 1440px desktop and 390px
mobile viewport. All five pages were inspected. Actual replay, acknowledgement,
investigation, note saving, simulated quarantine/release, resolution, model-card
controls, search/filter results and empty states worked. Mobile laboratory/history
had no horizontal page overflow. The browser reconnected after server restart,
and the final browser error/warning log was empty. The two navigation/formatting
issues found during rehearsal were fixed and rechecked.

### Integration, Windows and export checks

The actual PowerShell `-Setup` path installed the pinned packages, ran `npm ci`,
built the frontend and launched the application. Launch without setup also served
the production console, using loopback and a custom port. PowerShell parsing and
`git diff --check` pass. Package compatibility check passed.

Real HTTP/WebSocket rehearsal passed all seven scenarios (108 scored flows),
with actual SHAP, full response transitions, notes, apply/release, filtered CSV,
paginated totals, PDF export and all challenge reveals. The saved JSON contains
the measured timings and raw outcomes. The challenge includes a false positive
on its Normal example and a false negative on its Fuzzers example; neither was
removed or relabeled. Both incident PDFs were rendered and visually checked.

### Dependency security and preservation checks

Full npm audit (production and development): **0 reported vulnerabilities**.
`pip-audit` of the fully enumerated pinned runtime: **0 known vulnerabilities**
after updates, as of this check. The initial scans found the older Starlette,
pytest and Vite advisories. These scans are point-in-time checks, not a guarantee
against unknown vulnerabilities. Relevant upstream evidence:
[Starlette Windows advisory](https://github.com/Kludex/starlette/security/advisories/GHSA-wqp7-x3pw-xc5r),
[Vite WebSocket advisory](https://github.com/vitejs/vite/security/advisories/GHSA-p9ff-h696-f583).

**42 original model, notebook and research-report files** match the supplied ZIP
byte-for-byte (SHA-256 comparison). No retraining, test-label tuning, model metric
changes, push or merge occurred. The local `main` branch retains the archive
baseline, and improvements are committed separately.

## Remaining limitations

- Single-user, single-process, loopback research demonstration with no login/RBAC.
  These hardening changes do not make it an Internet-facing production SOC.
- Device identities, replay timestamps and containment are simulated. No live
  ingestion, packet capture, endpoint isolation or firewall enforcement is added.
- Severity is a transparent heuristic for triage, not a validated impact model.
  Frozen detectors still produce false positives and misses. Scores are not
  calibrated probabilities, and SHAP is not causal evidence.
- Full training/evaluation reproduction requires the absent official raw CSVs.
  Preserved evidence and bundled replay predictions were checked; no new full
  dataset accuracy claim, calibration fit or analyst user-study result is made.
- Initial dependency setup needs internet. The source archive excludes installed
  Python/npm environments; subsequent operation works with local assets/models.
  Network adapters were not disabled during QA. Windows was exercised directly;
  macOS/Linux installation instructions were reviewed but not executed here.
- Browser checks were performed in the available in-app browser. There is no new
  automated cross-browser end-to-end suite. Recharts 2 remains deprecated; a major
  chart migration is deferred to avoid unnecessary compatibility changes.
- The original release hardware benchmark remains historical. Rehearsal timings
  include pacing and concurrent workload and are not a performance comparison.
- SQLite is appropriate for this local scope. No retention scheduler, multi-user
  coordination, off-host backups or distributed replay worker was introduced.

## Follow-up local launch verification

The local manual-test launch serves frontend and backend together at
`http://127.0.0.1:8000/`. All five pages were checked against backend data. A
transient blank topology during live replay was reproduced and fixed by retaining
React Flow node measurements across new snapshots. All five nodes stayed visible
during the repeated replay and device-selection changes. The frontend suite now
passes 13 tests, including two measurement regressions, and the production build
passes. No backend/model/dependency changes were needed for this follow-up.

## Comprehensive browser testing — 4 December 2026

Interacted with the running Windows website through browser automation, using
the actual controls and download links. All 64 browser test groups passed after
fixing one history-search defect. The detailed results, observed values,
screenshots and downloaded evidence are in
[`reports/browser-e2e-2026-12-04/`](reports/browser-e2e-2026-12-04/).
The machine-readable record is [`report.json`](reports/browser-e2e-2026-12-04/report.json).

| Requested area | Verified behavior |
| --- | --- |
| Command Center | All four replay scenarios; start, pause, resume, stop, restart, scenario change and reset; counters, charts, severity, comparison and incident timeline navigation. |
| Network Map | All five devices, selection and details, live updates, zoom/fit, persistent simulated quarantine and released topology. |
| Threat Investigation | Threshold-aware scores, signed SHAP, acknowledge/investigate/resolve, escaped persistent notes, cancel/apply/release quarantine, assistant topics and PDF download. |
| AI Laboratory | All 36 partition/mode/detector combinations match saved evaluation counts and rounded metrics; threshold extremes, four held-out families, SHAP labels and independent live settings. |
| Reports & History | Pagination, exact ID and text search, combined filters, current replay, empty results, native date inputs, invalid-range recovery, refresh and CSV/PDF downloads. |
| Demo mode | All four guided scenes; dialog close/Escape; all three jury challenges; labels hidden before reveal; actual false-positive and false-negative outcomes retained. |

The search fix in `app/store.py` includes displayed endpoint names and decision
labels in the existing shared query predicate. Previously, “DNS Services” found
no records while “dns” worked. Browser retests covered all four endpoint names,
displayed decisions, combined filters and an 82-row matching CSV export. Eight
regression cases were added to `tests/test_workflows.py`.

Validation after the fix: **49 backend tests passed**, **13 frontend tests
passed**, and the production build passed. No dependencies or trained artifacts
changed. Both downloaded PDFs were checked for content and rendered layout;
the four CSV downloads contained the expected 1, 5, 271 and 82 records.

Low False Alarm mode reduced binary false alerts from four to two on the same
24 normal replay flows; review-band incidents are excluded from binary alerts.
Saved evaluation matrices also demonstrate the accompanying increase in missed
attacks. These observations do not replace the validated evaluation results.

The run added demonstration records to local SQLite history and one analyst
note to test incident SA-00240, which is resolved. All test quarantines were
released. Original incidents through SA-00218 were not edited. The app remains
running at `http://127.0.0.1:8000/`, with a completed 60-flow Balanced mixed replay.
The offline assistant remains a scoped evidence-based helper, and quarantine
remains simulated. Testing covered the local in-app Chromium browser, not a
cross-browser or production load campaign. One replay-completion wait timed out;
the following UI observation and final statistics confirmed completion without
an application error. No changes were pushed or merged.

## Modified-file inventory

The following inventory compares the final improvement checkout with local `main`.

<!-- inventory -->

| Status | File |
| --- | --- |
| A | `IMPROVEMENTS.md` |
| M | `README.md` |
| M | `app/main.py` |
| M | `app/store.py` |
| A | `app/triage.py` |
| M | `defense/academic-report.md` |
| M | `defense/architecture.md` |
| M | `defense/backup/README.md` |
| M | `defense/backup/ai-laboratory.jpg` |
| M | `defense/backup/command-center.jpg` |
| M | `defense/backup/investigation.jpg` |
| M | `defense/backup/known-incident.pdf` |
| M | `defense/backup/network-map.jpg` |
| M | `defense/backup/unfamiliar-incident.pdf` |
| M | `defense/demo-script.md` |
| M | `defense/jury-questions.md` |
| M | `defense/study-guide.md` |
| A | `frontend/dist/assets/charts-D5Ds0IKF.js` |
| D | `frontend/dist/assets/index-B7imrDNV.js` |
| D | `frontend/dist/assets/index-BcAmP-gI.css` |
| A | `frontend/dist/assets/index-BwKCYua6.js` |
| A | `frontend/dist/assets/index-DyFxreqz.css` |
| A | `frontend/dist/assets/topology-BphrGK8K.js` |
| M | `frontend/dist/index.html` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/data.ts` |
| A | `frontend/src/logic.ts` |
| M | `frontend/src/main.tsx` |
| M | `frontend/src/styles.css` |
| A | `frontend/tests/console.test.mjs` |
| M | `frontend/vite.config.ts` |
| M | `launch.ps1` |
| A | `reports/application-verification.json` |
| M | `requirements-lock.txt` |
| M | `requirements-runtime.txt` |
| M | `requirements.txt` |
| M | `src/sentinel_release_check.py` |
| A | `tests/test_workflows.py` |

A = added, M = modified, D = removed (superseded generated build asset).
