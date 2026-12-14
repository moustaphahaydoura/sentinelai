# Submission verification — 2026-12-08

The three submission blockers are resolved. The exact runtime and research-wrapper
exports, their source and frozen metadata, all required application files, tests,
research reports and production assets are committed. V1 remains the default.

## Isolated checkout

Tested application/packaging commit: `d06fda0`. A new detached Git worktree was
created from this commit with no virtual environments, npm dependencies, SQLite
history, raw datasets or research caches. Only the two allowlisted exports were
present under the final processed-data directory.

Using Python 3.12.16 x64, Node 24.21.0 and npm 11.19.0:

- `launch.ps1 -Setup -Port 8766` created a new application venv, installed pinned
  requirements, ran `npm ci`, built the frontend and started the server.
- Python packages were installed from separately prepared wheels using the
  documented offline wheelhouse method. The wheels were downloaded from the
  pinned requirements; no installed environment was copied. npm installed 77
  packages against its lockfile and reported zero audit vulnerabilities.
- A separate new research venv installed `requirements-lock.txt`, including
  XGBoost. Both environments passed `pip check`. The application environment
  had no XGBoost installation.
- All rebuilt production assets matched the package's SHA-256 values exactly.
  `/` and all four referenced JS/CSS assets returned HTTP 200.
- V1 started as default; RF31 was available. Both engines completed the identical
  six-flow replay through the running HTTP server, and Reset returned to V1.
- A subsequent `launch.ps1 -Port 8766` restart succeeded without setup, with
  package-index access disabled and npm offline. V1 and RF31 remained available.
  The temporary verification server was then stopped.
- The portable verifier checked 45 packaged file hashes, all three modes and four
  optional-queue configurations, development evidence and SHAP reconstruction.
- The original research wrapper matched runtime scores/ranks within `1e-12`
  and all routing decisions exactly in every configuration. The existing parity
  tests additionally cover all 13 packaged original/experimental replay examples.
- A separate cold-process runtime verification blocked external socket connections
  and name resolution. Startup, inference, explanations and queue replay passed
  with zero external attempts. No training modules or XGBoost were imported by
  the runtime-only check.
- The RF31 walkthrough produced six flows: two immediate alerts, two RF reviews
  and two service IF investigations. These selected examples demonstrate routing;
  their counts are not model-evaluation metrics.

Results: **23 integration tests passed**, **14 frontend tests passed**, production
build and both dependency checks passed. The previous 117-test backend/research
suite and five-page browser evidence remain preserved; the entire functional
testing process was not repeated. [Machine-readable results](fresh-checkout.json)
omit local absolute paths. Detailed temporary logs/databases stay Git-ignored in
the isolated checkout. This documentation-only verification commit does not
change the tested application or artifacts.

## Preservation and file review

SHA-256 comparison found **1,175** pre-existing model, research implementation,
report and processed-artifact files unchanged. Original V1/legacy models and all
earlier study evidence remain available. Current research setup guides were made
portable; their original versions and large checkpoints are additionally retained
in the separate archive described by [research-archive.json](research-archive.json).
That archive was tested and every member checked against its content manifest.

The two exported joblib files total **45,066,910 bytes**. No raw CSV, environment,
node_modules, SQLite history, credential file, temporary cache or research archive
is tracked. Small curated demonstration flows and synthetic browser-export
evidence remain intentional project/test assets. The Git allowlist admits only
the runtime and parity exports; other processed artifacts remain ignored.

The candidate-file credential pattern scan found no secrets. Seven historical
files originally contained absolute provenance references, including notebook
output. The 2026-12-14 portability migration normalizes those paths and updates
the affected runtime integrity records, retaining original fingerprints. See
[path-review.json](path-review.json) and [PORTABILITY.md](PORTABILITY.md). Pattern scanning cannot prove the absence
of every possible secret. The relative runtime manifest and Git attributes make
the package relocatable without altering original freezes.

## Remaining limits and integration history

There are no remaining submission packaging/startup blockers from these checks.
Nonblocking Starlette/httpx, matplotlib/pyparsing, Recharts and bundler warnings
remain in the pinned dependencies. They did not prevent installation or tests.
The npm esbuild install-script notice also did not prevent the successful build.
No dependency migration was added to this packaging task.

RF31 remains experimental, Fuzzer recall remains limited, service IF adds optional
analyst workload, and independent validation/live network protection are still
unavailable. Historical results were neither regenerated nor improved by packaging.
Normal startup needs no research archive; detailed checkpoint-based audits require
the separately delivered archive and documented CSVs. Future training belongs in
a separate disposable study checkout as described in the portable guide.

Historical packaging commit order on `improvement/soc-reliability`:

1. `1d1ab31`: grouped research sources, measured evidence, selection protocols/tests.
2. `e3360ab`: completed application integration, frontend assets and functional evidence.
3. `d06fda0`: exact exports, portable setup, integrity checks and narrow exclusions.
4. Final documentation commit: this verification, final file review and PR draft.

The application and packaging changes are now integrated on `main` in
`moustaphahaydoura/sentinelai`. [PR.md](PR.md) is retained as the historical
integration description. The fresh-checkout results above describe their named
2026-12-08 revision; they are not a new test run of later documentation changes.
