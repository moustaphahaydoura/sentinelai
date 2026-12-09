"""Export measured triage examples and a controlled stress window for the console."""
import argparse
import json
from pathlib import Path

import numpy as np

from src.preprocess import build_preprocessor
from src.robust_ids.audit import explanations, shift_index
from src.robust_ids.data import ROOT, development, inputs, predictors
from src.robust_ids.experiment import triage, write_json
from src.robust_ids.metrics import entropy, flagged, summarize
from src.robust_ids.models import VIEWS, anomaly_models, calibrated_probabilities, candidates


def export(evidence, train, test):
    cfg = evidence["config"]
    closed = evidence["scopes"]["closed"]
    name = closed["supervised_selection"]
    model, omitted = candidates(cfg["seed"], extended=True)[name]
    stages = development(train, None, cfg["seed"], cfg["development_folds"])
    stages["test"] = test
    inputs = {part: predictors(frame.drop(columns=list(omitted))) for part, frame in stages.items()}
    fitter = build_preprocessor(stages["fit"].drop(columns=list(omitted))).fit(inputs["fit"])
    model.fit(fitter.transform(inputs["fit"]), stages["fit"].label)

    def probability(frame):
        matrix = fitter.transform(frame)
        return model.booster_.predict(matrix) if name.startswith("lgbm") else model.predict_proba(matrix)[:, 1]

    raw = {part: probability(inputs[part]) for part in VIEWS}
    method, maps = calibrated_probabilities(raw, stages["calibration"].label, stages["validation"].label)
    if method != closed["supervised"][name]["calibrator"]:
        raise ValueError("Replayed calibration did not reproduce the benchmark")
    scores = maps[method]
    p = scores["test"]
    a = anomaly_models(stages, cfg, extended=False)["isolation"]["scores"]["test"]
    threshold = closed["strategies"]["or"]["operating_points"][
        f"fpr_{cfg['sensitivity_budget']:g}"]["validation_selection"]["threshold"]
    review_band = min(closed["selective_at_budget"], key=lambda budget: abs(float(budget) - .1))
    cutoff = closed["selective_at_budget"][review_band]["entropy_cutoff"]
    u = entropy(p)
    decisions = triage(p, a, u > cutoff, threshold)
    y = test.label.to_numpy() == 1
    actual = summarize(y, flagged(np.maximum(p, a), threshold))
    reference = closed["strategies"]["or"]["operating_points"][f"fpr_{cfg['sensitivity_budget']:g}"]["official"]
    if any(actual[k] != reference[k] for k in ("tp", "fp", "tn", "fn")):
        raise ValueError("Replay scorer differs from the benchmark")

    cases = (
        (decisions == "normal") & ~y,
        (decisions == "known") & y,
        (decisions == "anomaly") & y,
        (decisions == "review") & y,
        np.isin(decisions, ["known", "anomaly"]) & ~y,
    )
    indices = [int(ix[np.argmin(p[ix])] if case == 2 else ix[0]) for case, mask in enumerate(cases)
               for ix in (np.flatnonzero(mask),) if len(ix)]
    contributions = explanations({"model": model, "pre": fitter, "omitted": omitted}, test, indices)
    flows = []
    for index in indices:
        ranked = sorted(contributions[index].items(), key=lambda pair: -abs(pair[1]))[:5]
        row = test.iloc[index]
        flows.append({"decision": str(decisions[index]), "family": row.attack_cat, "truth": int(row.label),
                      "protocol": row.proto, "service": row.service, "state": row.state,
                      "known_probability": float(p[index]), "anomaly_percentile": float(a[index]),
                      "entropy": float(u[index]), "supervised_shap": [
                          {"feature": feature, "value": value} for feature, value in ranked]})

    stress = test.state.eq("int").to_numpy() & ~y
    validation = stages["validation"]
    benign = validation.label.eq(0).to_numpy()
    columns = ("sttl", "sbytes", "rate")
    shifts = {key: shift_index(validation.loc[benign, key], test.loc[stress, key]) for key in columns}
    shifts["attack_probability"] = shift_index(scores["validation"][benign], p[stress])
    result = {"model": name, "calibrator": method, "alerts_at_replay_threshold": actual, "replay": flows,
              "controlled_shift": {"window": "Benign INT stress window", "n": int(stress.sum()),
                                   "warning": any(value > .25 for value in shifts.values()), "measures": shifts,
                                   "measured_fpr": float(flagged(np.maximum(p, a)[stress], threshold).mean())}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--report", type=Path, default=ROOT / "reports/robust-ids/pilot.json")
    args = parser.parse_args()
    evidence = json.loads(args.report.read_bytes())
    train, test, hashes = inputs(args.raw)
    if hashes != evidence["source_sha256"]:
        raise ValueError("Replay inputs differ from the benchmark sources")
    write_json(args.report.with_name("triage.json"), export(evidence, train, test))


if __name__ == "__main__":
    main()
