"""Portable integrity records must still reject tampered or escaping paths."""
import json
from hashlib import sha256

import pytest

from research.freeze import resolve_snapshot_path, verify_freeze
from research.final_runtime import verify_snapshot


def test_portable_snapshot_verifiers_detect_tampering(tmp_path, monkeypatch):
    import research.freeze as freeze
    # Simulate moving the resolver and a repository-relative artifact together.
    source = tmp_path / "research/freeze.py"
    source.parent.mkdir()
    monkeypatch.setattr(freeze, "__file__", str(source))
    artifact = tmp_path / "model.bin"
    artifact.write_bytes(b"original model")
    files = {"model.bin": sha256(artifact.read_bytes()).hexdigest()}
    snapshot = {"path_format": "repository-relative-v1", "files_sha256": files,
                "candidate_fingerprint": sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()}
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(snapshot))
    for verify in (verify_freeze, verify_snapshot):
        assert verify(path)["candidate_fingerprint"] == snapshot["candidate_fingerprint"]
    artifact.write_bytes(b"tampered model")
    for verify in (verify_freeze, verify_snapshot):
        with pytest.raises(ValueError, match="changed"):
            verify(path)


@pytest.mark.parametrize("name", ["../outside.bin", "..\\outside.bin", "/outside.bin", "C:/outside.bin", "C:outside.bin"])
def test_portable_snapshot_rejects_escape_and_absolute_paths(tmp_path, name):
    with pytest.raises(ValueError, match="path"):
        resolve_snapshot_path({"path_format": "repository-relative-v1"}, name, tmp_path)
