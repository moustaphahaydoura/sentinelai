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

- Existing five backend tests cover main workflows, but omit malformed inputs,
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

## Verification and delivered changes

Populated after staged implementation and final checks. Research evaluation files
remain historical evidence; new application verification is recorded separately.
