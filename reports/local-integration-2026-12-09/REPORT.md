# Local combined integration — 2026-12-09

The local `integration/sentinelai-final` branch combines application head
`8c3f267` with latest fetched `origin/moustafa` at `d36691b`. The original branch
pointers and remote branches are preserved. This report describes integration
verification, not a new ML experiment or deployment.

## Conflict resolution and retained behavior

- `app/main.py`: retained both `/api/evaluation/experimental` and `/api/research`.
  RF31 integrity checks, frozen inference, optional queues, V1 default/reset,
  incident provenance, validation and security controls are unchanged. The saved
  uncertainty report has lazy loading, successful-read caching and useful 503s.
- `frontend/src/main.tsx`: retained RF31 development comparison/budgets/model card,
  uncertainty calibration/family/review/drift/selected-example panels, V1 historical
  evidence and all existing console workflows. Preserved shared hash navigation,
  incident deep links and the teammate's `#research` Laboratory shortcut. Research
  controls never switch the running detector. Loading/error/retry behavior is
  consistent; drift counts now use the same included records in numerator and
  denominator, including the controlled-shift record when present.
- `frontend/dist/index.html`: regenerated from combined source rather than manually
  mixing bundle entries. Final entry is `index-D_eQimz9.js`; the old contributor
  entry bundles are not retained. Chart/topology chunks and current CSS remain.
- Documentation keeps the RF31 grouped-development, uncertainty historical-test
  and NetFlow chronological/cross-domain protocols separate. Their metrics do not
  establish a matched model comparison or independent validation of RF31. Original
  research guides, code, reports and evidence remain available.

## Verification

- Full backend/research suite: **137 passed**, zero failures/skips (15 existing
  dependency deprecation warnings). Includes both contributors' tests and five
  new combined-endpoint/cache/error regressions; existing research-wrapper
  inference parity remains covered. No training pipeline was invoked.
- Frontend: **15 passed**, including research-alias and incident routing checks.
  TypeScript and Vite production build passed. No new dependency was added.
- Updated combined runtime inventory: **48 file hashes passed**. It adds the
  teammate's JSON loader and two saved report files; original RF31 model and
  freeze fingerprints remain unchanged. **298** protected model/research/source/
  evidence records across both contributors were byte-compared with their branch
  originals, with no changes. Generated frontend outputs were rebuilt separately.
- Cold offline verification blocked external connections/name lookup and recorded
  **zero external attempts**, exercising both research APIs, all twelve RF31
  mode/queue combinations, SHAP reconstruction, six-flow routing and Reset. It
  verified runtime does not import XGBoost/training modules.
- Interactive browser checks passed on all five pages: both Laboratory panels,
  research mode/calibration/Fuzzers controls, saved next-flow/reveal/SHAP, RF31
  switching/queues, six-flow replay (2 immediate alerts, 2 reviews, 2 investigations),
  reloadable incident links, notes/acknowledgement, quarantine/map/release, offline
  assistant, exact history search/priority filters, historical-model explanations
  after V1 rollback, demo walkthrough and default Reset. No JS console errors
  were observed. The combined app is left in V1/Balanced/idle at speed 1.
- Actual localhost export APIs returned HTTP 200: a valid 2,996-byte incident PDF
  and filtered CSV with exactly incident ID 1 and experimental-model provenance.
  Browser PDF download-event capture stalled/reset the automation session, so a
  successful browser download assertion is not claimed; API output was verified
  independently. This tooling limitation remains for manual checking.

[Machine-readable verification](verification.json) records the measured checks.
Temporary databases, test logs, dependencies and caches remain Git-ignored.
Original evidence files are not regenerated or overwritten by this report.

## Running locally

Open **http://127.0.0.1:8767/** or **http://127.0.0.1:8767/#research**. This isolated
checkout has its own ignored SQLite history. The existing server on port 8000 was
not changed. The local server uses the previously installed pinned application
Python environment; no LightGBM/XGBoost installation is required to view saved
research. In a separate clean installation, the unchanged Windows launcher
supports `.\launch.ps1 -Setup -Port 8767` after stopping any server on that port.

No features or trained models were added, no thresholds were retuned, no research
results were recomputed and no remote push or merge was performed. This integration
keeps V1 as default and RF31 experimental. It does not deploy the teammate's
research classifiers, validate a live extractor or claim live network protection.
