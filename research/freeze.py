"""Auditable pre-evaluation artifact freeze; provenance control, not a data-access sandbox."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath


def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def resolve_snapshot_path(snapshot, filename, root=None):
    """Resolve portable snapshot entries without allowing paths outside the checkout."""
    if snapshot.get("path_format") != "repository-relative-v1":
        return Path(filename)
    root = (Path(root) if root is not None else Path(__file__).resolve().parents[1]).resolve()
    name = filename.replace("\\", "/")
    if Path(name).is_absolute() or PureWindowsPath(name).drive:
        raise ValueError("Frozen path must be repository-relative")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Frozen path escapes the repository")
    return path


def freeze_candidate(protocol, config, thresholds, selection, artifacts, output):
    """Snapshot files before historical test evaluation; never loads model pickles."""
    protocol, config, thresholds, selection = map(lambda p: Path(p).resolve(), (protocol, config, thresholds, selection))
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("An existing freeze must not be overwritten")
    spec = json.loads(protocol.read_text())
    evidence = json.loads(selection.read_text())
    if evidence.get("selection_scope") != "training_only" or evidence.get("test_used_for_selection") is not False:
        raise ValueError("Selection evidence must explicitly exclude historical test data")
    if evidence.get("protocol_fingerprint") != spec["fingerprint"]:
        raise ValueError("Selection evidence belongs to another protocol")
    limits = json.loads(thresholds.read_text())
    for mode in ("maximum", "balanced", "low"):
        if mode not in limits or not all(k in limits[mode] for k in ("attack", "anomaly", "review")):
            raise ValueError("Freeze all operating thresholds before evaluation")
        import math
        if not all(isinstance(limits[mode][k], (int, float)) and not isinstance(limits[mode][k], bool)
                   and math.isfinite(limits[mode][k]) for k in ("attack", "anomaly", "review")):
            raise ValueError("Thresholds must be finite numeric values")
    paths = [protocol, config, thresholds, selection, *[Path(p).resolve() for p in artifacts]]
    snapshot = {"frozen_utc": datetime.now(timezone.utc).isoformat(),
                "protocol_fingerprint": spec["fingerprint"],
                "files_sha256": {str(p): file_hash(p) for p in paths},
                "scope": "Pre-registration and tamper/change detection. Selection evidence is an auditable declaration, not proof that no person inspected tests."}
    snapshot["candidate_fingerprint"] = sha256(json.dumps(snapshot["files_sha256"], sort_keys=True).encode()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(snapshot, indent=2) + "\n")
    return snapshot


def verify_freeze(path):
    snapshot = json.loads(Path(path).read_text())
    for filename, expected in snapshot["files_sha256"].items():
        if file_hash(resolve_snapshot_path(snapshot, filename)) != expected:
            raise ValueError(f"Frozen input changed: {filename}")
    calculated = sha256(json.dumps(snapshot["files_sha256"], sort_keys=True).encode()).hexdigest()
    if calculated != snapshot["candidate_fingerprint"]:
        raise ValueError("Candidate fingerprint does not match the snapshot")
    return snapshot


def record_test_access(snapshot_path, ledger, purpose):
    snapshot = verify_freeze(snapshot_path)
    record = {"access_utc": datetime.now(timezone.utc).isoformat(),
              "candidate_fingerprint": snapshot["candidate_fingerprint"],
              "protocol_fingerprint": snapshot["protocol_fingerprint"], "purpose": purpose}
    ledger = Path(ledger)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as output:
        output.write(json.dumps(record) + "\n")
    return record


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    for name in ("protocol", "config", "thresholds", "selection", "output"):
        freeze.add_argument("--" + name, required=True)
    freeze.add_argument("--artifacts", nargs="+", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--snapshot", required=True)
    access = commands.add_parser("access")
    access.add_argument("--snapshot", required=True)
    access.add_argument("--ledger", required=True)
    access.add_argument("--purpose", required=True)
    args = vars(cli.parse_args())
    command = args.pop("command")
    if command == "freeze":
        result = freeze_candidate(**args)
    elif command == "verify":
        result = verify_freeze(args["snapshot"])
    else:
        result = record_test_access(args["snapshot"], args["ledger"], args["purpose"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
