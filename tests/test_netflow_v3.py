import hashlib
from io import BytesIO

import numpy as np
import pandas as pd
import pytest

from src.netflow_v3 import acquire, pipeline
from src.netflow_v3.benchmark import aligned, fitted_alignment, operating_threshold, training_selection
from src.netflow_v3.pipeline import clean_sample, exclude_family, feature_view, sample_file, temporal_partitions
from src.netflow_v3.schema import END, ENDPOINTS, FLOW_FEATURES, FLOW_NUMERIC, PORTS, START, V3_FIELDS, validate_header


BASE = 1_500_000_000_000


def flow(offset, src="192.0.2.1", dst="192.0.2.2", label=0, family="Benign", duration=100):
    row = dict.fromkeys(V3_FIELDS, 0)
    row.update({key: 1 for key in FLOW_NUMERIC})
    row.update({START: BASE + offset, END: BASE + offset + duration, "PROTOCOL": 6,
                "IPV4_SRC_ADDR": src, "IPV4_DST_ADDR": dst, "Label": label, "Attack": family})
    return row


def test_v3_header_requires_temporal_fields_and_rejects_ambiguous_aliases():
    assert len(V3_FIELDS) == 55
    assert validate_header([f" {name} " for name in V3_FIELDS])[START] == f" {START} "
    with pytest.raises(ValueError, match=START):
        validate_header([name for name in V3_FIELDS if name != START])
    with pytest.raises(ValueError, match="Duplicate"):
        validate_header([*V3_FIELDS, f" {START} "])


def test_file_order_sampling_does_not_depend_on_batch_size(tmp_path):
    path = tmp_path / "flows.csv"
    pd.DataFrame([flow(index) for index in range(12)]).to_csv(path, index=False)
    small, total = sample_file(path, chunk_rows=3, stride=5, block_rows=2)
    large, _ = sample_file(path, chunk_rows=12, stride=5, block_rows=2)
    assert total == 12
    assert small[START].tolist() == [BASE + index for index in [0, 1, 5, 6, 10, 11]]
    pd.testing.assert_frame_equal(small, large)


def test_download_resumes_partial_bytes_and_checks_final_digest(tmp_path, monkeypatch):
    contents = b"verified benchmark data"
    split_at = 9
    partial = tmp_path / "source.parquet.partial"
    partial.write_bytes(contents[:split_at])
    domain = {"asset": "source", "mirror_bytes": len(contents), "mirror_sha256": hashlib.sha256(contents).hexdigest()}

    def response(request, timeout):
        assert request.get_header("Range") == f"bytes={split_at}-"
        stream = BytesIO(contents[split_at:])
        stream.status = 206
        stream.headers = {"Content-Range": f"bytes {split_at}-{len(contents) - 1}/{len(contents)}"}
        return stream

    monkeypatch.setattr(acquire, "urlopen", response)
    acquire.download(domain, "pinned", tmp_path)
    assert (tmp_path / "source.parquet").read_bytes() == contents
    assert not partial.exists()


def test_fetch_missing_releases_download_and_preserves_supplied_input(tmp_path, monkeypatch):
    supplied = tmp_path / "known.csv"
    supplied.write_bytes(b"local flow data")
    domains = {key: {"name": key, "asset": key} for key in ("known", "external")}
    staged = []

    def download_missing(domain, revision, directory):
        assert domain["asset"] == "external"
        path = directory / "external.parquet"
        path.write_bytes(b"downloaded flow data")
        staged.append(path)
        return "Verified"

    def prepare(path, config, key, domain):
        return path.read_bytes()

    monkeypatch.setattr(pipeline, "download", download_missing)
    monkeypatch.setattr(pipeline, "_prepare_domain", prepare)
    loaded = pipeline.load_domains({"domains": domains, "mirror_revision": "pinned"}, tmp_path, fetch_missing=True)
    assert loaded == {"known": b"local flow data", "external": b"downloaded flow data"}
    assert supplied.is_file()
    assert not staged[0].parent.exists()


def test_invalid_timestamps_and_conflicting_flow_labels_are_audited():
    shared = flow(0)
    repeated = flow(1)
    inconsistent = {**flow(4), "Label": 0, "Attack": "DoS"}
    frame = pd.DataFrame([
        shared, {**shared, "Attack": "DDoS", "Label": 1}, repeated, repeated,
        flow(2, duration=-1), inconsistent, flow(5, label=1, family="DDoS attacks-LOIC-HTTP"),
    ])
    cleaned, audit = clean_sample(frame)
    assert audit["invalid_time_rows"] == 1
    assert audit["invalid_or_conflicting_label_rows"] == 1
    assert audit["conflicting_record_rows_excluded"] == 2
    assert audit["exact_record_copies_excluded"] == 1
    view = feature_view(cleaned, "cic2018", 1000)
    assert set(view.features.columns).isdisjoint({*ENDPOINTS, *PORTS, START, END, "Attack", "Label", "domain", "family"})
    assert view.metadata["family"].tolist() == ["benign", "denial_of_service"]


def test_temporal_split_discards_crossing_flows_and_enforces_embargo():
    frame = pd.DataFrame([flow(i * 1000, duration=1) for i in range(20)])
    frame.loc[2, END] = BASE + 19000
    parts, cuts = temporal_partitions(frame, "primary", [0.50, 0.75], 2000)
    assert parts["train"][END].max() < cuts[0]
    assert parts["validation"][START].min() >= cuts[0] + 2000
    assert parts["validation"][END].max() < cuts[1]
    assert parts["test"][START].min() >= cuts[1] + 2000
    assert (parts["train"][START] == BASE + 2000).sum() == 0


def test_behavior_uses_prior_completed_flows_across_neither_ties_nor_domains():
    rows = pd.DataFrame([flow(500), flow(0, duration=600), flow(400), flow(200), flow(1300)])
    view = feature_view(rows, "unsw", 300)
    assert view.metadata[END].tolist() == [BASE + offset for offset in [300, 500, 600, 600, 1400]]
    assert view.features["source_recent_flows"].tolist() == [0.0, 1.0, 2.0, 2.0, 0.0]
    assert view.features["source_recent_bytes"].tolist() == [0.0, 2.0, 4.0, 4.0, 0.0]
    later = feature_view(rows.iloc[[0]], "ton", 300)
    assert later.features["source_recent_flows"].iloc[0] == 0
    assert np.isfinite(view.features.to_numpy()).all()
    assert set(FLOW_FEATURES).issubset(view.features.columns)


def test_matched_training_excludes_held_out_family_in_both_domains():
    rows = pd.DataFrame([flow(i) for i in range(100)] + [
        flow(100 + i, label=1, family="Reconnaissance") for i in range(100)
    ] + [flow(200, label=1, family="DoS")])
    primary = feature_view(rows, "unsw", 500)
    auxiliary = feature_view(rows, "bot", 500)
    held_out = "denial_of_service"
    selected = training_selection(exclude_family(primary, held_out, 500),
                                  exclude_family(auxiliary, held_out, 500), cap=25, seed=42)
    assert set(selected) == {"single", "multi"}
    for lists in selected.values():
        parts = [view.metadata.iloc[indices] for view, indices in lists]
        combined = pd.concat(parts)
        assert combined["Label"].value_counts().to_dict() == {0: 50, 1: 50}
        assert "denial_of_service" not in set(combined["family"])
    assert [len(indices) for _, indices in selected["multi"]] == [50, 50]


def test_held_out_source_flow_is_removed_from_causal_history():
    rows = pd.DataFrame([flow(0, label=1, family="DoS"), flow(100)])
    view = feature_view(rows, "unsw", 500)
    assert view.features["source_recent_flows"].iloc[1] == 1
    filtered = exclude_family(view, "denial_of_service", 500)
    assert filtered.features["source_recent_flows"].iloc[0] == 0


def test_alignment_applies_earlier_unlabeled_statistics_to_a_disjoint_frame():
    source = pd.DataFrame({"IN_BYTES": [1.0, 7.0, 31.0], "protocol_tcp": [0.0, 1.0, 1.0]})
    target = pd.DataFrame({"IN_BYTES": [3.0, 15.0, 63.0], "protocol_tcp": [1.0, 0.0, 1.0]})
    coefficients = fitted_alignment(source, target)
    later = pd.DataFrame({"IN_BYTES": [7.0], "protocol_tcp": [1.0]})
    mapped = aligned(later, coefficients)
    assert coefficients["columns"] == ["IN_BYTES"]
    assert mapped["IN_BYTES"].iloc[0] == pytest.approx(3.0)
    assert mapped["protocol_tcp"].iloc[0] == 1.0
    assert later["IN_BYTES"].iloc[0] == 7.0


def test_threshold_respects_benign_false_positive_budget_when_scores_tie():
    benign = np.array([0.0] * 98 + [0.5, 0.5])
    threshold = operating_threshold(benign, 0.01)
    assert np.mean(benign > threshold) <= 0.01
