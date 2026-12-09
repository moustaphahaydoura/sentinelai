# SentinelAI controlled offline experimental integration

Final verification completed **8 December 2026**. Status: **ready for controlled offline experimental use**. The application is running at [http://127.0.0.1:8000/](http://127.0.0.1:8000/) with **Original V1 selected, Balanced mode, and experimental queues disabled**. No model training, optimization, threshold changes, GitHub push or merge occurred in this integration.

## Implemented behavior

The new engine adapter loads the existing frozen RF31 runtime bundle after checking its pinned fingerprint and file hashes. It calls the preserved inference implementation and uses the artifact's fitted preprocessing, forest and operating policies. The alert model has 31 inputs, 200 trees, depth 20, minimum leaf 2, max_features 0.5, max_samples 0.85 and seed 42. No frozen artifact or saved research result was rewritten.

V1 remains the startup and Reset default. Selecting **Optimized RF31 · experimental** initially chooses Low false alarms. Stop an active or paused replay before changing its engine, operating mode or optional queues. Detection-setting changes begin a new run; history remains in SQLite. **Return to V1** switches back when stopped. Reset restores V1/Balanced and disables experimental queues.

RF alone produces immediate attack alerts. Optional RF-score review and service-specific IF produce separate, exclusive investigation cases. Priority is immediate alert, RF review, then service anomaly investigation. Queue catches never erase immediate missed attacks, and IF does not promote an experimental RF alert to Critical. Both queues are initially disabled. No response is automatic; quarantine and release remain explicitly simulated.

Each incident preserves the engine, model version, profile, thresholds and queue settings used at detection. SHAP uses that recorded RF after an engine switch; its baseline plus all contributions reconstructs that model's score. SHAP does not explain IF or causality. The frozen RF31 bundle has no normal percentile bands, so V1 bands are not reused. Anomaly evidence is null/disabled when its optional queue was not computed. Enabled IF ranks use the frozen service-specific normal references, with global fallback.

Command Center separates immediate alerts, anomaly cases and RF review in counters, charts and incident labels. The Laboratory adds the saved V1/RF31 development comparison, confusion matrices, conditional confidence intervals and fixed alert-budget points. Its controls never change replay thresholds. Existing V1 historical results remain separately labelled. Both available engines score identical replay rows in the same order and operating mode; only the selected engine writes incidents. V1 held-out-family demonstrations are explicitly not RF31 unseen-family tests because RF31 was trained with all families.

## Frozen parameters and thresholds

Frozen architecture: `rf_feature_selected`. Runtime version: `sentinel-rf31-experimental-2026-12-07`.

| Mode | RF immediate-alert cutoff | Optional RF-review cutoff | Optional service-IF investigation rank |
| --- | --- | --- | --- |
| low | 0.74225 | 0.7141649689767445 | 0.9953020134228188 |
| balanced | 0.5123262296214424 | 0.4997332653553418 | 0.9948078920041536 |
| maximum | 0.16527839667860356 | 0.14026167367562206 | 0.9946308724832215 |

Runtime bundle SHA-256: `295bb0f359967cae14cc87ed785a2e2230cb2966a920345372181ff0f830e5c8`.

Pinned candidate fingerprint: `e7b2a0b7dfa9dec4fe12d5c14ede2b1aa2e3ca96a4f17b9efe9b4efc04a8355e`.

The exact feature order, fitted preprocessing and all estimator parameters remain in the preserved [final configuration](../final-selection-2026-12-07/final_config.json) and [runtime freeze](../final-selection-2026-12-07/runtime_freeze.json). The nine removed explicit timing fields are dur, rate, sinpkt, dinpkt, sjit, djit, tcprtt, synack and ackdat. TTL remains; retained load features are time-derived and ct_* counters require connection history. This is not a time-free or stateless extractor. Alert-only inference needs 31 fields; enabling service IF requires the 40-feature union.

## Research numbers displayed

These are the actual saved **five-fold grouped development results, canonical estimator seed 42, Low mode, 107,740 rows**. They describe model procedures refitted inside grouped roles, not a new evaluation of the final fitted weights or deployed V1 weights. Feature/parameter selection and threshold calibration occurred in separate development roles. Replay examples are not an accuracy estimate.

| Procedure | Precision | Recall | F1 | FPR | False positives | Missed attacks |
| --- | --- | --- | --- | --- | --- | --- |
| V1 hybrid procedure | 97.06% | 83.12% | 89.55% | 2.71% | 1405 | 9427 |
| Retuned original RF | 97.48% | 83.91% | 90.19% | 2.33% | 1210 | 8989 |
| Optimized RF31 procedure | 97.50% | 85.33% | 91.01% | 2.36% | 1224 | 8191 |

The full seed/fold confidence intervals and limitations remain in the unchanged [model-selection report](../final-selection-2026-12-07/REPORT.md). No new optimized historical-test result or independent-validation result was produced. Existing V1 historical evidence was retained under its original scope.

## Test results

| Check | Result and evidence |
| --- | --- |
| Backend/research regression | **117 passed**, 0 failures/errors/skips, 118.66 seconds; [JUnit](backend-tests.xml). This completed run was retained during the usage-limit interruption. |
| New integration/parity coverage | 23 new tests, including 12 combinations of three modes and both optional queue booleans against the preserved research wrapper on 13 replay/development examples; score/rank agreement tolerance 1e-12, exact route agreement, and SHAP reconstruction tolerance 1e-6. |
| Frontend unit tests | **14 passed**, 0 failures; [log](frontend-tests.txt). |
| Final production build | TypeScript checks and Vite build **passed**, 2067 modules; [final build log](frontend-build.txt). |
| Browser walkthrough | All five pages, engine selection, default-off queues, channel accounting, investigation, notes, acknowledgement, simulated quarantine/release, device selection, assistant, development comparison, budget explorer, historical labels, CSV/PDF downloads, V1 rollback and original demo verified; [checklist](browser-tests.json). |
| Responsive/browser console | Desktop 1440x1000 and mobile 375x812 checked; mobile document/content widths both 360px, no horizontal document overflow; no captured console errors. |
| Final-built frontend smoke check | Loaded `index-Du9nVOzM.js`; separate immediate/anomaly/review chart labels visible; selected walkthrough completed with 6 flows and 2 cases per channel, no console errors; [evidence](final-build-browser.json). |
| Windows launch script | Unchanged `launch.ps1` successfully started the default 8000 server and an isolated 8765 server; both restarted to V1; bundled JS/CSS returned HTTP 200; [HTTP/startup evidence](http-startup-verification.json). |
| Cold offline startup | Existing application `.venv`; external DNS/connections blocked inside the process before application/model imports; V1 startup, RF31 walkthrough, SHAP, PDF, CSV, assistant and Reset passed, with **0 external attempts** and no XGBoost/training-module imports; [result](offline-verification.json), [log](offline-verification-log.txt). |
| Preservation | **1157 prior model, research, report and data files checked; 0 changed**. V1 source/preprocessing, launcher and dependency/package files unchanged; large artifact remains Git-ignored. |

The offline check is a process-level outbound-network guard, not an OS-firewall change or physical network-disconnection test. Dependency installation was not repeated: no new package or runtime download was necessary. The browser can use bundled scripts, fonts and assets under the existing self-only security policy.

An initial full regression attempt had one experimental workflow timeout while 116 tests passed. The unchanged 30-second deadline then passed in a focused recheck. Status polling was reduced from 40ms to 100ms, and the subsequent full 117-test run passed; that workflow took 4.68 seconds. No detector/model/threshold change was used to address it. The first browser download-event helper stalled; the actual CSV and PDF were subsequently downloaded through the browser helper and their saved contents verified. These are resolved test-tool/timing issues, not omitted successful checks.

Fifteen dependency deprecation warnings remain (Matplotlib/pyparsing and FastAPI/Starlette/httpx). Vite reports the existing third-party `use client` directive being ignored during bundling. Neither warning prevented the completed tests/build. No dependency versions were changed to silence warnings.

## Changed files

| File | Integration change |
| --- | --- |
| [app/detection.py](../../app/detection.py) | New offline engine adapter, pinned artifact integrity checks, exact frozen inference and model-specific SHAP, saved development evidence. |
| [app/experimental_replay.json](../../app/experimental_replay.json) | Six selected development/calibration examples with provenance for the optional queue walkthrough; no training or evaluation. |
| [app/main.py](../../app/main.py) | Engine/queue controls, stable replay settings, same-flow comparisons, incident model provenance and development evidence endpoint. |
| [app/store.py](../../app/store.py) | Experimental severity/search consistency and model/queue provenance in CSV/PDF exports; existing persistence retained. |
| [app/triage.py](../../app/triage.py) | RF alerts and separate investigation priorities; no IF promotion to Critical for experimental RF. |
| [frontend/src/data.ts](../../frontend/src/data.ts) | Typed engine settings, channels, nullable uncomputed anomaly evidence and research comparisons. |
| [frontend/src/logic.ts](../../frontend/src/logic.ts) | Distinct experimental alert/anomaly/review explanation text. |
| [frontend/src/main.tsx](../../frontend/src/main.tsx) | Engine selector and rollback, optional queues, distinct channel charts, recorded-model SHAP, saved research comparison and budget explorer. |
| [frontend/src/styles.css](../../frontend/src/styles.css) | Consistent responsive engine/research controls. |
| [frontend/tests/console.test.mjs](../../frontend/tests/console.test.mjs) | Additional experimental channel/nullable-score regression test. |
| [tests/test_experimental_integration.py](../../tests/test_experimental_integration.py) | 23 integration tests including 12 mode/queue parity configurations, SHAP, integrity fallback, strict controls, comparison accounting and rollback. |
| [README.md](../../README.md) | Experimental controls, offline requirements, runtime versus research test commands and API scope. |
| [defense/architecture.md](../../defense/architecture.md) | Experimental integration addendum; original V1 diagrams/results retained. |
| [defense/demo-script.md](../../defense/demo-script.md) | Optional queue walkthrough, scope disclosures and rollback instructions. |
| [frontend/dist/assets/index-DhEZzUao.css](../../frontend/dist/assets/index-DhEZzUao.css) | Generated production frontend build. |
| [frontend/dist/assets/index-Du9nVOzM.js](../../frontend/dist/assets/index-Du9nVOzM.js) | Generated production frontend build. |
| [frontend/dist/index.html](../../frontend/dist/index.html) | Generated production frontend build. |

The report directory contains the new evidence, preservation snapshot, screenshots, downloaded samples, [verification script](verify_integration.py), [modified-file inventory](modified-files.json) and manifest. Pre-existing uncommitted changes in IMPROVEMENTS.md and tests/test_workflows.py were retained; they were not created by this integration. app/store.py also had an existing improvement before this phase; integration changes extend it without discarding that work. The original deck and V1 historical materials were not regenerated; the architecture/demo Markdown files explain the optional experimental extension.

## Reproduction and manual testing

From the prepared repository root, run `.\launch.ps1` and open [localhost](http://127.0.0.1:8000/). No Node/build or network access is required for an already prepared build. V1 is selected by default. Choose RF31, keep Low false alarms, explicitly enable both optional queues, select **Experimental queue walkthrough**, then start replay. Its six selected development/calibration examples intentionally include normal and attack records in each channel. They show incorrect decisions too and are not a new evaluation.

For the remaining verification checks, use the existing environments:

```powershell
# Stop servers before rebuilding frontend/dist.
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
# Full suite requires the prepared research environment.
..\..\work\sentinel-research-venv\Scripts\python.exe -m pytest -q tests
# Runtime-only offline/preservation audit, using retained regression evidence.
.venv\Scripts\python.exe reports/experimental-integration-2026-12-07/verify_integration.py
```

The verification script uses a temporary isolated database. Browser tests used `runtime/experimental-browser-test.sqlite3` on 8765. The normal 8000 history was retained, and its final state was V1/idle. The isolated 8765 test server was stopped after verification; the normal 8000 server remains running. No Git push, merge or commit was performed; the branch remains `improvement/soc-reliability`.

## Remaining limitations

The integration is ready for a controlled offline university demonstration, not production or live-network protection. Compatible independent validation data is still unavailable locally. The benchmark has already guided development; internal grouping/seed evidence does not establish new-site generalization. Fuzzer detection remains weak (56.34% mean Low-mode development recall across the earlier estimator seeds). Attack-family metrics are binary-detection slices, not an integrated family classifier.

Service IF adds analyst workload and should remain optional and separate from alerts; RF-score review was more useful on known development attacks. Workload is a count of cases, not measured SOC analyst time. No attack probability calibration, normal percentile bands for RF31, live feature extractor, packet capture, independent validation or automatic containment was added. Enabling IF needs all 40 compatible fields; missing fields are rejected rather than zero-filled. The large frozen artifact is intentionally not added to Git; a new checkout needs the matching locally preserved files to enable the experimental option. If its integrity check fails, V1 remains available.

## Screenshots

![Final Command Center with separate experimental channels](command-center-final.jpg)

![Laboratory development comparison](laboratory-comparison.jpg)

![Recorded-model SHAP investigation](investigation-shap.jpg)

![Simulated quarantine on the network map](network-map.jpg)

![Mobile laboratory](mobile-laboratory.jpg)
