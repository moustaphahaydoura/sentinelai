# Submission path portability - 2026-12-14

The submission uses repository-relative report and snapshot paths. Notebook output
and verification logs omit machine-specific workspace prefixes. The presentation
builder names its actual `@oai/artifact-tool` dependency and still requires
`SENTINEL_ARTIFACT_MODULES` to locate that package. This cleanup does not make the
presentation builder a dependency-free command.

The research models, preprocessing objects, thresholds, numerical study results,
and original freeze timestamps are unchanged. Snapshot keys are now portable;
their fingerprints therefore change. Each migrated snapshot retains its original
fingerprint in `original_candidate_fingerprint`. The runtime snapshot also hashes
the updated portable loader, its path resolver, and the migrated parent snapshot.
The application pins the new package fingerprint and continues to verify every
covered file before loading the model. No integrity check has been removed.

[The migration inventory](portability-migration.json) records the original Git
revision and before/after hashes. Original snapshot bytes remain available at that
revision and in the optional historical research archive. Earlier report hashes,
preservation inventories and test logs describe their original checkpoints; they
are historical evidence, not current package checksums or a new model evaluation.
Use `runtime-manifest.json` and `tools/verify_submission.py` for the current package.

Submission instructions now describe the integrated main branch. The earlier PR
description and fresh-checkout results remain labelled as historical records.
