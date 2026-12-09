"""Evaluate a calibrated lightweight hybrid on untouched NetFlow v3 domains."""
import argparse
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

from src.netflow_v3.benchmark import aligned, fitted_alignment, training_selection
from src.netflow_v3.config import DEFAULT_CONFIG, DEFAULT_INPUT, load_config
from src.netflow_v3.pipeline import FlowView, load_domains
from src.netflow_v3.schema import END, FLOW_FEATURES, START
from src.robust_ids.experiment import write_json
from src.robust_ids.metrics import flagged, operating_points, summarize
from src.robust_ids.models import benign_percentile, calibrated_probabilities
from src.sentinel import forest


CORE = ("IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS", "duration_ms",
        "protocol_tcp", "protocol_udp", "protocol_icmp", "protocol_other")


def source_periods(view, embargo_ms):
    meta = view.metadata
    cut = np.quantile(meta[START], [.70, .85], method="higher")
    conditions = (meta[END] < cut[0], (meta[START] >= cut[0] + embargo_ms) & (meta[END] < cut[1]),
                  meta[START] >= cut[1] + embargo_ms)
    return [FlowView(view.features.loc[mask], meta.loc[mask]) for mask in conditions], cut.astype(int).tolist()


def evaluate_transfer(domains, config):
    primary = domains["unsw"]
    (source, cal, fusion), cuts = source_periods(primary.partitions["train"], config["embargo_seconds"] * 1000)
    validation = primary.partitions["validation"]
    auxiliary = domains["bot"].partitions["train"] if "bot" in domains else None
    subsets = training_selection(source, auxiliary, config["max_training_rows_per_class_per_domain"], config["seed"])
    report = {"seed": config["seed"], "train_cuts_unix_ms": cuts,
              "sources": {key: data.audit for key, data in domains.items()}, "runs": {}}
    for feature_set, columns in (("core", list(CORE)), ("flow", list(FLOW_FEATURES))):
        for setting, parts in subsets.items():
            x = np.concatenate([view.features.iloc[ix][columns].to_numpy() for view, ix in parts])
            y = np.concatenate([view.metadata.iloc[ix].Label.to_numpy() for view, ix in parts])
            detector = forest(config["seed"]).fit(x, y)
            novelty = IsolationForest(n_estimators=100, max_samples=256, n_jobs=4,
                                      random_state=config["seed"]).fit(x[y == 0])

            def components(matrix):
                values = matrix[columns].to_numpy()
                return detector.predict_proba(values)[:, 1], -novelty.score_samples(values)

            profiles = {"calibration": cal.features, "fusion": fusion.features, "validation": validation.features,
                        "unsw/test": primary.partitions["test"].features}
            for name, domain in domains.items():
                if domain.audit["role"] == "external":
                    target = domain.partitions
                    profiles[f"{name}/test"] = target["test"].features
                    selection = fitted_alignment(source.features[columns], target["adapt"].features[columns])
                    profiles[f"{name}/adapted"] = aligned(target["test"].features[columns], selection)
            scores = {key: components(frame) for key, frame in profiles.items()}
            method, choices = calibrated_probabilities({key: pair[0] for key, pair in scores.items()},
                                                      cal.metadata.Label, validation.metadata.Label)
            p = choices[method]
            reference = scores["calibration"][1][cal.metadata.Label.eq(0).to_numpy()]
            a = {key: benign_percentile(pair[1], reference) for key, pair in scores.items()}
            variants = {"probability": p, "isolation": a,
                        "or": {key: np.maximum(p[key], a[key]) for key in profiles}}
            comparison = {}
            for name, predictor in variants.items():
                point = operating_points(validation.metadata.Label, predictor["validation"], (), (.05,))["fpr_0.05"]
                measurements = {}
                for tag, vector in predictor.items():
                    if "/" in tag:
                        domain, protocol = tag.split("/")
                        view = domains[domain].partitions["test"]
                        measurements[tag] = summarize(
                            view.metadata.Label, flagged(vector, point["threshold"]),
                            families=view.metadata.Attack)
                comparison[name] = {"validation": point, "measurements": measurements}
            report["runs"][f"{feature_set}/{setting}"] = {
                "features": columns, "training_rows": len(y), "calibrator": method, "strategies": comparison,
            }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input-root", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=Path("runtime/robust-ids/transfer.json"))
    parser.add_argument("--domains", nargs="+", choices=("unsw", "cic2018", "ton", "bot"))
    parser.add_argument("--fetch-missing", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    if args.domains:
        config["domains"] = {key: value for key, value in config["domains"].items() if key in args.domains}
    if "unsw" not in config["domains"] or not {"ton", "cic2018"}.intersection(config["domains"]):
        parser.error("Select UNSW and at least one external domain")
    domains = load_domains(config, args.input_root, args.fetch_missing)
    write_json(args.output, evaluate_transfer(domains, config))


if __name__ == "__main__":
    main()
