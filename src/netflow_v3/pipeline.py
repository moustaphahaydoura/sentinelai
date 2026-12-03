"""Deterministic v3 acquisition views, chronological partitions and leakage audits."""
import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from src.netflow_v3.acquire import checksum, download
from src.netflow_v3.config import DEFAULT_CONFIG, DEFAULT_INPUT, PARTITIONS, load_config
from src.netflow_v3.schema import (
    BEHAVIOR_FEATURES, END, ENDPOINTS, EXPORTED_DURATION, FLOW_FEATURES, FLOW_NUMERIC, PORTS, READ_FIELDS, START,
    coarse_family, normalize_category, validate_header,
)


@dataclass(frozen=True)
class FlowView:
    features: pd.DataFrame
    metadata: pd.DataFrame


@dataclass(frozen=True)
class DomainData:
    partitions: dict[str, FlowView]
    audit: dict


def _read_batches(path, chunk_rows):
    if path.suffix == ".parquet":
        from pyarrow.parquet import ParquetFile

        data = ParquetFile(path)
        aliases = validate_header(data.schema.names)
        columns = [aliases[name] for name in READ_FIELDS]
        for batch in data.iter_batches(batch_size=chunk_rows, columns=columns):
            yield batch.to_pandas().loc[:, columns].set_axis(READ_FIELDS, axis=1)
    else:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            aliases = validate_header(next(csv.reader(stream), []))
        columns = [aliases[name] for name in READ_FIELDS]
        for batch in pd.read_csv(path, usecols=columns, chunksize=chunk_rows, encoding="utf-8-sig"):
            yield batch.loc[:, columns].set_axis(READ_FIELDS, axis=1)


def sample_file(path, chunk_rows, stride, block_rows):
    chunks = []
    offset = 0
    for batch in _read_batches(path, chunk_rows):
        positions = np.arange(offset, offset + len(batch))
        sample = (positions % stride) < block_rows
        if sample.any():
            chunks.append(batch.loc[sample].copy())
        offset += len(batch)
    if not chunks:
        raise ValueError(f"{path.name}: no rows available")
    return pd.concat(chunks, ignore_index=True), offset


def clean_sample(frame):
    frame = frame.copy()
    numeric_columns = [START, END, EXPORTED_DURATION, "PROTOCOL", *PORTS, *FLOW_NUMERIC, "Label"]
    for column in numeric_columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    # Supported benchmark timestamps are Unix milliseconds in the range 2000–2100.
    time_valid = (
        frame[START].between(946684800000, 4102444800000)
        & frame[END].between(946684800000, 4102444800000)
        & (frame[END] >= frame[START])
        & frame[START].mod(1).eq(0)
        & frame[END].mod(1).eq(0)
    )
    flow = frame.loc[:, FLOW_NUMERIC]
    attributes_valid = (
        np.isfinite(flow).all(axis=1) & flow.ge(0).all(axis=1)
        & frame["PROTOCOL"].between(0, 255) & frame["PROTOCOL"].mod(1).eq(0)
    )
    endpoints_valid = frame[list(ENDPOINTS)].notna().all(axis=1)
    for port in PORTS:
        endpoints_valid &= frame[port].between(0, 65535) & frame[port].mod(1).eq(0)
    categories = frame["Attack"].fillna("").astype(str).map(normalize_category)
    labels_valid = (
        frame["Label"].isin([0, 1])
        & categories.ne("")
        & categories.isin(["benign", "normal"]).eq(frame["Label"].eq(0))
    )
    valid = time_valid & attributes_valid & endpoints_valid & labels_valid
    audit = {
        "sampled_rows": len(frame),
        "invalid_time_rows": int((~time_valid).sum()),
        "invalid_flow_attribute_rows": int((~attributes_valid).sum()),
        "invalid_endpoint_metadata_rows": int((~endpoints_valid).sum()),
        "invalid_or_conflicting_label_rows": int((~labels_valid).sum()),
        "invalid_rows_excluded": int((~valid).sum()),
    }
    frame = frame.loc[valid].copy()
    if frame.empty:
        raise ValueError("No valid labeled flow rows with Unix-millisecond completion times")
    frame[[START, END]] = frame[[START, END]].astype("int64")
    frame["Label"] = frame["Label"].astype("int8")
    frame["Attack"] = frame["Attack"].astype(str).str.strip()
    audit["export_duration_differs_from_elapsed_rows"] = int(
        frame[EXPORTED_DURATION].ne(frame[END] - frame[START]).sum()
    )

    keys = [*ENDPOINTS, *PORTS, "PROTOCOL", START, END, *FLOW_NUMERIC]
    repeated = frame.duplicated(keys, keep=False)
    duplicate_rows = frame.loc[repeated]
    conflict = duplicate_rows.groupby(keys, sort=False)["Attack"].transform("nunique").gt(1)
    conflict |= duplicate_rows.groupby(keys, sort=False)["Label"].transform("nunique").gt(1)
    frame = frame.drop(index=conflict[conflict].index)
    audit["conflicting_record_rows_excluded"] = int(conflict.sum())
    audit["exact_record_copies_excluded"] = int(frame.duplicated(keys).sum())
    return frame.drop_duplicates(keys).reset_index(drop=True), audit


def temporal_partitions(frame, role, fractions, embargo_ms):
    starts = frame[START].to_numpy()
    cuts = np.quantile(starts, fractions, method="higher").astype(np.int64).tolist()
    if len(set(cuts)) != len(cuts):
        raise ValueError("Timestamp ties collapsed two partition boundaries")
    partitions = {}
    for number, name in enumerate(PARTITIONS[role]):
        mask = np.ones(len(frame), dtype=bool)
        if number:
            mask &= starts >= cuts[number - 1] + embargo_ms
        if number < len(cuts):
            mask &= frame[END].to_numpy() < cuts[number]
        part = frame.loc[mask].sort_values(END, kind="stable").reset_index(drop=True)
        if part.empty:
            raise ValueError(f"{role}/{name}: empty partition after the time embargo")
        partitions[name] = part
    return partitions, cuts


def _recent(frame, endpoint, lookback_ms, include_bytes=False):
    """Use strictly earlier completions, including the left edge of the lookback."""
    times = frame[END].to_numpy()
    counts = np.zeros(len(frame), dtype=float)
    totals = np.zeros(len(frame), dtype=float) if include_bytes else None
    volume = (frame["IN_BYTES"] + frame["OUT_BYTES"]).to_numpy(dtype=float) if include_bytes else None
    for indices in frame.groupby(endpoint, sort=False).indices.values():
        group_times = times[indices]
        left = np.searchsorted(group_times, group_times - lookback_ms, side="left")
        right = np.searchsorted(group_times, group_times, side="left")
        counts[indices] = right - left
        if include_bytes:
            prefix = np.concatenate(([0.0], np.cumsum(volume[indices])))
            totals[indices] = prefix[right] - prefix[left]
    return counts, totals


def _add_history(features, metadata, lookback_ms):
    history = metadata[[*ENDPOINTS, END]].assign(IN_BYTES=features["IN_BYTES"], OUT_BYTES=features["OUT_BYTES"])
    features["source_recent_flows"], features["source_recent_bytes"] = _recent(
        history, ENDPOINTS[0], lookback_ms, include_bytes=True
    )
    features["destination_recent_flows"], _ = _recent(history, ENDPOINTS[1], lookback_ms)


def feature_view(frame, domain, lookback_ms):
    frame = frame.sort_values(END, kind="stable").reset_index(drop=True)
    features = frame.loc[:, FLOW_NUMERIC].astype("float64")
    features["duration_ms"] = frame[END] - frame[START]
    proto = frame["PROTOCOL"]
    features["protocol_tcp"] = proto.eq(6)
    features["protocol_udp"] = proto.eq(17)
    features["protocol_icmp"] = proto.isin([1, 58])
    features["protocol_other"] = ~proto.isin([1, 6, 17, 58])
    for measure, field in (("byte", "BYTES"), ("packet", "PKTS")):
        inbound, outbound = features[f"IN_{field}"], features[f"OUT_{field}"]
        total = inbound + outbound
        features[f"outbound_{measure}_fraction"] = (outbound / total.where(total.ne(0))).fillna(0)
    features["has_return_packets"] = features["OUT_PKTS"].gt(0)
    metadata = frame[[*ENDPOINTS, *PORTS, START, END, "Label", "Attack"]].copy()
    metadata["domain"] = domain
    metadata["family"] = [coarse_family(domain, attack, label)
                          for attack, label in zip(metadata["Attack"], metadata["Label"], strict=True)]
    _add_history(features, metadata, lookback_ms)
    return FlowView(features.loc[:, BEHAVIOR_FEATURES].astype("float64"), metadata)


def exclude_family(view, family, lookback_ms):
    keep = view.metadata["family"].ne(family)
    features, metadata = view.features.loc[keep].copy(), view.metadata.loc[keep].copy()
    # Removed source events must also disappear from other source rows' predictors.
    _add_history(features, metadata, lookback_ms)
    return FlowView(features, metadata)


def _partition_summary(view):
    metadata = view.metadata
    return {
        "rows": len(metadata),
        "benign": int(metadata["Label"].eq(0).sum()),
        "attacks": int(metadata["Label"].eq(1).sum()),
        "native_classes": {key: int(value) for key, value in metadata["Attack"].value_counts().items()},
        "held_out_family_counts": {key: int(value) for key, value in metadata["family"].value_counts().items()
                                   if ":" not in key and key != "benign"},
        "first_start_utc": pd.to_datetime(metadata[START].min(), unit="ms", utc=True).isoformat(),
        "last_completion_utc": pd.to_datetime(metadata[END].max(), unit="ms", utc=True).isoformat(),
    }


def input_file(root, domain):
    filenames = [(name + suffix) for suffix in (".parquet", ".csv")
                 for name in dict.fromkeys((domain["asset"], domain["name"]))]
    path = next((root / filename for filename in filenames if (root / filename).is_file()), None)
    if path is None:
        raise FileNotFoundError(f"Expected one of {', '.join(filenames)} in {root}")
    return path


def _prepare_domain(path, config, key, domain):
    sha256 = checksum(path)
    if path.suffix == ".parquet" and sha256 != domain["mirror_sha256"]:
        raise ValueError(f"{path.name}: pinned mirror SHA-256 mismatch")
    sampled, total = sample_file(path, config["chunk_rows"], domain["stride"], domain["block_rows"])
    cleaned, audit = clean_sample(sampled)
    parts, cuts = temporal_partitions(cleaned, domain["role"], domain["cuts"], config["embargo_seconds"] * 1000)
    views = {name: feature_view(part, key, config["behavior_seconds"] * 1000) for name, part in parts.items()}
    audit.update(
        dataset=domain["name"], role=domain["role"], doi=domain["doi"], input_file=path.name, input_bytes=path.stat().st_size,
        sha256=sha256, source=("pinned_parquet_mirror" if path.suffix == ".parquet" else "local_csv"),
        rows_scanned=total, split_cuts_utc=[pd.to_datetime(value, unit="ms", utc=True).isoformat() for value in cuts],
        boundary_rows_excluded=len(cleaned) - sum(len(view.features) for view in views.values()),
        partitions={name: _partition_summary(view) for name, view in views.items()},
    )
    print(f"{domain['name']}: prepared {sum(len(view.metadata) for view in views.values()):,} sampled flows", flush=True)
    return DomainData(views, audit)


def load_domains(config, root=DEFAULT_INPUT, fetch_missing=False):
    loaded = {}
    for key, domain in config["domains"].items():
        try:
            path = input_file(root, domain)
        except FileNotFoundError:
            if not fetch_missing:
                if domain["role"] == "auxiliary":
                    continue
                raise
            # Limit temporary disk use to one domain while keeping supplied files intact.
            root.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".netflow-download-", dir=root) as directory:
                staging = Path(directory)
                print(download(domain, config["mirror_revision"], staging), flush=True)
                loaded[key] = _prepare_domain(input_file(staging, domain), config, key, domain)
        else:
            loaded[key] = _prepare_domain(path, config, key, domain)
    return loaded


def audit_domains(loaded):
    result = {}
    primary = next(data for data in loaded.values() if data.audit["role"] == "primary").partitions["train"]
    source_signatures = pd.util.hash_pandas_object(primary.features.loc[:, FLOW_FEATURES], index=False)
    for key, data in loaded.items():
        evaluation = data.partitions["test"].features
        test_signatures = pd.util.hash_pandas_object(evaluation.loc[:, FLOW_FEATURES], index=False)
        result[key] = {
            **data.audit,
            "test_rows_with_exact_baseline_vector_in_primary_train": int(test_signatures.isin(source_signatures).sum()),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input-root", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--fetch-missing", action="store_true", help="Download and release each missing domain in turn")
    parser.add_argument("--output", type=Path, default=Path("runtime/netflow-v3-audit.json"))
    args = parser.parse_args()
    result = audit_domains(load_domains(load_config(args.config), args.input_root, args.fetch_missing))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote schema and split audit to {args.output}")


if __name__ == "__main__":
    main()
