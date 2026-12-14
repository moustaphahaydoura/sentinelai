# Runtime files

Snapshot paths are relative to the repository. The runtime verifies their
checksums before loading models. Original snapshot fingerprints are retained in
`original_candidate_fingerprint`. Use `runtime-manifest.json` and
`tools/verify_submission.py` to check the current package.
