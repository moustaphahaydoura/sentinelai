# Pull request draft

Title: **Improve SentinelAI SOC reliability and integrate frozen experimental RF31**

## Description

SentinelAI now provides a consistent offline SOC demonstration with incident
investigation, response simulation, saved history and clearer model evidence.
The frozen RF31 experimental engine can be selected alongside the original V1
engine, which remains the startup and Reset default. RF alerts, optional RF
review and service IF investigation use separate channels with recorded model
provenance and matching SHAP explanations.

The branch includes the grouped baseline, V2, targeted optimization and final
selection research sources, tests and measured reports. The AI Laboratory uses
saved development evidence and labels historical test results separately. No
independent validation or live-network protection is claimed.

The submission packages the exact runtime export and original-wrapper parity
export with an explicit two-file allowlist, freeze metadata, dependency locks,
frontend production assets and a portable hash/runtime verifier. Installation
and research instructions describe separate environments and optional research
archives. Raw datasets, training caches, environments and local incident history
are excluded. Original models and research evidence are preserved.

## Validation

- Existing integration evidence: 117 backend/research tests, 14 frontend tests,
  production build, browser workflows on all five pages and inference parity.
- Isolated Windows checkout at `d06fda0`: fresh launcher setup, both engines,
  identical frontend rebuild, 45 packaged hashes, 23 integration tests and 14
  frontend tests passed. Both Python dependency checks passed.
- Offline startup/inference checks recorded zero external connection attempts;
  all 12 mode/queue configurations passed frozen research-wrapper parity. The
  six-flow queue walkthrough produced 2 alerts, 2 reviews and 2 investigations.
- Details and limitations: `submission/VERIFICATION.md` and
  `submission/fresh-checkout.json`. No dataset or research checkpoint was copied
  into the fresh checkout. Full historical suites were not unnecessarily repeated.

## Review and rollback

Review research evidence separately from the application integration, then the
artifact/portable-install packaging commits. Use **Return to V1** or Reset for
application rollback. No original model has been replaced. RF31 is experimental;
the service IF queue adds analyst workload and is disabled by default. The
packaging step does not retrain, tune thresholds or add application features.
