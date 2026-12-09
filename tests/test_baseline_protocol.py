import numpy as np
import pandas as pd
import pytest

from research.protocol import (assert_disjoint, canonical_hash, compare_metrics,
                               counts_metrics, decisions, grouped_bootstrap,
                               inner_thresholds, make_folds, measure)


def example():
    rows = []
    for group in range(40):
        for duplicate in range(2):
            rows.append({"x": group, "label": group % 2, "attack_cat": "Normal" if group % 2 == 0 else "Generic"})
    return pd.DataFrame(rows)


def test_confusion_orientation_and_zero_divisions():
    result = measure([0, 0, 1, 1, 1], [0, 1, 0, 1, 1])
    assert result["confusion_matrix"] == [[1, 1], [1, 2]]
    assert result["precision"] == result["recall"] == 2 / 3
    assert counts_metrics([0, 0, 0, 0])["f1"] == 0


def test_duplicate_groups_never_cross_roles_and_repeated_splits_match():
    frame = example()
    folds, assignment, digest = make_folds(frame)
    repeated, other, other_digest = make_folds(frame)
    assert digest == other_digest and np.array_equal(assignment, other)
    assert np.array_equal(assignment[::2], assignment[1::2])
    for fold, again in zip(folds, repeated):
        for role in ("fit", "tune", "evaluation"):
            assert np.array_equal(fold[role], again[role])
        assert sum(len(fold[role]) for role in ("fit", "tune", "evaluation")) == len(frame)


def test_conflicting_labels_stay_in_same_feature_group():
    frame = example()
    frame.loc[1, ["label", "attack_cat"]] = [1, "Generic"]
    _, assignment, _ = make_folds(frame)
    assert assignment[0] == assignment[1]


def test_threshold_selection_rejects_outer_or_fit_scores():
    frame = example()
    fold = make_folds(frame)[0][0]
    with pytest.raises(ValueError, match="only the inner"):
        inner_thresholds(frame, fold["fit"], fold["tune"], fold["evaluation"], np.zeros(len(frame)), np.zeros(len(frame)))
    with pytest.raises(ValueError, match="overlap"):
        assert_disjoint(np.array([1, 1, 2]), [0], [1])


def test_hybrid_is_or_and_raw_score_scales_are_not_added():
    outputs = decisions(np.array([.8, .1, .3]), np.array([.1, .7, .1]), {"attack": .5, "anomaly": .6})
    assert outputs["hybrid"].tolist() == [True, True, False]


def test_comparison_detects_single_count_difference():
    actual = counts_metrics([10, 2, 1, 7])
    expected = {**actual, "fp": 3}
    differences = compare_metrics(actual, expected, "test")
    assert [row["metric"] for row in differences if not row["matches"]] == ["fp"]


def test_cluster_bootstrap_reproducible_and_bounds_contain_constant_case():
    first = grouped_bootstrap([0, 0, 1, 1], [0, 0, 1, 1], [1, 1, 2, 2], replicates=30)
    assert first == grouped_bootstrap([0, 0, 1, 1], [0, 0, 1, 1], [1, 1, 2, 2], replicates=30)
    assert first["accuracy"] == [1, 1]
    assert canonical_hash({"a": 1, "b": 2}) == canonical_hash({"b": 2, "a": 1})


def test_outer_labels_cannot_change_inner_thresholds(monkeypatch):
    import research.protocol as protocol
    frame = example()
    role = make_folds(frame)[0][0]
    calls = []

    def picker(y, attack, anomaly):
        calls.append(y.copy())
        return {"attack": float(np.mean(y))}

    monkeypatch.setattr(protocol, "pick_modes", picker)
    values = np.zeros(len(role["tune"]))
    first = inner_thresholds(frame, role["fit"], role["tune"], role["evaluation"], values, values)
    altered = frame.copy()
    altered.loc[role["evaluation"], "label"] = 1 - altered.loc[role["evaluation"], "label"]
    second = inner_thresholds(altered, role["fit"], role["tune"], role["evaluation"], values, values)
    assert first == second
    assert np.array_equal(calls[0], frame.iloc[role["tune"]].label.to_numpy())


def test_output_guard_rejects_original_model_directory(monkeypatch):
    import research.baseline as baseline
    monkeypatch.setattr(baseline, "OUT", baseline.ROOT / "models/sentinel-v1")
    with pytest.raises(ValueError, match="Unsafe result path"):
        baseline.initialize()


def test_candidate_freeze_detects_changes_and_logs_test_access(tmp_path):
    import json
    from research.freeze import freeze_candidate, record_test_access, verify_freeze
    protocol, config, thresholds, selection, artifact = [tmp_path / name for name in ("protocol.json", "config.json", "thresholds.json", "selection.json", "replica.bin")]
    protocol.write_text(json.dumps({"fingerprint": "fixed"}))
    config.write_text("{}")
    thresholds.write_text(json.dumps({m: {"attack": .5, "anomaly": .6, "review": .4} for m in ("maximum", "balanced", "low")}))
    selection.write_text(json.dumps({"selection_scope": "training_only", "test_used_for_selection": False, "protocol_fingerprint": "fixed"}))
    artifact.write_bytes(b"unchanged model")
    output = tmp_path / "freeze.json"
    snapshot = freeze_candidate(protocol, config, thresholds, selection, [artifact], output)
    assert verify_freeze(output)["candidate_fingerprint"] == snapshot["candidate_fingerprint"]
    ledger = tmp_path / "access.jsonl"
    record_test_access(output, ledger, "historical evaluation")
    assert json.loads(ledger.read_text())["protocol_fingerprint"] == "fixed"
    with pytest.raises(FileExistsError):
        freeze_candidate(protocol, config, thresholds, selection, [artifact], output)
    artifact.write_bytes(b"modified model")
    with pytest.raises(ValueError, match="changed"):
        record_test_access(output, ledger, "invalid access")
    assert len(ledger.read_text().splitlines()) == 1


def test_freeze_rejects_test_selected_candidate(tmp_path):
    import json
    from research.freeze import freeze_candidate
    protocol, config, thresholds, selection, artifact = [tmp_path / name for name in ("protocol.json", "config.json", "thresholds.json", "selection.json", "replica.bin")]
    for path in (protocol, config, thresholds):
        path.write_text(json.dumps({"fingerprint": "fixed"}))
    selection.write_text(json.dumps({"selection_scope": "test", "test_used_for_selection": True}))
    artifact.write_bytes(b"replica")
    with pytest.raises(ValueError, match="exclude historical"):
        freeze_candidate(protocol, config, thresholds, selection, [artifact], tmp_path / "freeze.json")


def test_dataset_digest_guard_does_not_depend_on_personal_workspace(tmp_path, monkeypatch):
    import research.baseline as baseline
    raw = tmp_path / "data/raw"
    raw.mkdir(parents=True)
    for part in ("training", "testing"):
        (raw / f"UNSW_NB15_{part}-set.csv").write_text("wrong benchmark")
    monkeypatch.setattr(baseline, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="Unexpected dataset"):
        baseline.load_data()


def test_preservation_guard_detects_original_file_changes(tmp_path, monkeypatch):
    import hashlib,json
    import research.baseline as baseline
    out, release = tmp_path / "reports/baseline-test", tmp_path / "models/sentinel-v1"
    out.mkdir(parents=True)
    release.mkdir(parents=True)
    original = tmp_path / "original.txt"
    original.write_bytes(b"original")
    model = release / "model.bin"
    model.write_bytes(b"frozen")
    (out / "protected_files.json").write_text(json.dumps({"original.txt": hashlib.sha256(original.read_bytes()).hexdigest()}))
    (release / "manifest.json").write_text(json.dumps({"checksums_sha256": {"model.bin": hashlib.sha256(model.read_bytes()).hexdigest()}}))
    monkeypatch.setattr(baseline, "ROOT", tmp_path)
    monkeypatch.setattr(baseline, "OUT", out)
    monkeypatch.setattr(baseline, "RELEASE", release)
    baseline.check_preservation()
    original.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="Protected original"):
        baseline.check_preservation()


def test_report_undefined_rates_are_not_rendered_as_measured_percentages():
    from research.reporting import percent
    assert percent(None) == percent(float("nan")) == "N/A"
    assert percent(.5) == "50.00%"
