# Submission package

Use [the portable installation and research guide](../REPRODUCIBILITY.md).
Normal startup needs neither datasets nor the separate research archive.

The only allowlisted files below `data/processed/` are:

| Artifact | Purpose | SHA-256 |
| --- | --- | --- |
| `final-selection-2026-12-07/final/runtime_bundle.joblib` | Website RF31 + optional service IF inference | `295bb0f359967cae14cc87ed785a2e2230cb2966a920345372181ff0f830e5c8` |
| `final-selection-2026-12-07/final/experimental_detector.joblib` | Original research wrapper for inference parity | `377cc97c9bfc10ff2dff248702c692e0ed0cfddb842e43d6df062f76cbb85d6a` |

The relative-path [runtime manifest](runtime-manifest.json) covers the exports,
preprocessing and policy code, original V1 release, immutable freeze metadata,
saved development comparison, dependency locks, launcher and production assets.
Run `python tools/verify_submission.py --files-only` to verify every listed hash.
Use the documented Python environments for runtime and research-wrapper checks.
Git attributes preserve frozen evidence bytes and avoid Windows newline changes
invalidating the hashes. No model was fitted or re-exported during packaging.

[Research archive metadata](research-archive.json) identifies a separately
delivered, optional checkpoint archive. It preserves pre-packaging evidence and
large research caches, including original versions of the four research guides
whose current setup commands were made portable. Raw CSVs, environments, npm
dependencies, SQLite history and credentials are excluded. Keep this archive
outside Git; it is unnecessary for either engine's normal operation.

See [verification results](VERIFICATION.md). Historical test exposure, weak
Fuzzer recall and lack of independent validation remain disclosed in the study
and integration reports.
