"""Train-only transforms and bounded CPU candidates."""
from io import BytesIO
from time import perf_counter, process_time

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, IsolationForest
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.neural_network import MLPRegressor
from sklearn.svm import OneClassSVM

from src.preprocess import build_preprocessor
from src.robust_ids.data import predictors
from src.robust_ids.metrics import calibration, entropy
from src.sentinel import forest


TTL = ("sttl", "dttl", "ct_state_ttl")
VIEWS = ("calibration", "fusion", "validation", "test")


def candidates(seed, extended):
    models = {"rf": (forest(seed), ())}
    if extended:
        from lightgbm import LGBMClassifier
        from xgboost import XGBClassifier

        models.update({
            "rf_cost": (forest(seed).set_params(n_estimators=120, class_weight={0: 3, 1: 1}), ()),
            "rf_without_ttl": (forest(seed).set_params(n_estimators=120), TTL),
            "extra_trees": (ExtraTreesClassifier(n_estimators=120, max_depth=20, n_jobs=4, random_state=seed), ()),
        })
        for name, weight in (("standard", 1.0), ("benign_cost", 0.45)):
            models[f"xgb_{name}"] = (XGBClassifier(
                n_estimators=150, max_depth=5, learning_rate=.08, tree_method="hist", n_jobs=4,
                random_state=seed, scale_pos_weight=weight), ())
            models[f"lgbm_{name}"] = (LGBMClassifier(
                n_estimators=150, num_leaves=31, max_depth=8, learning_rate=.08, random_state=seed,
                n_jobs=4, scale_pos_weight=weight, deterministic=True, force_col_wise=True, verbosity=-1), ())
    return models


def timed_inference(scorer, model, x, training_seconds):
    stream = BytesIO()
    joblib.dump(model, stream, compress=3)
    batch = x[:min(len(x), 2048)]
    scorer(batch[:1])
    cpu_start, start = process_time(), perf_counter()
    scorer(batch)
    elapsed = perf_counter() - start
    cpu = process_time() - cpu_start
    return {"training_s": training_seconds, "batch_rows": len(batch), "batch_ms": elapsed * 1000,
            "flows_per_second": len(batch) / elapsed, "cpu_seconds_per_wall_second": cpu / elapsed,
            "serialized_bytes": stream.tell()}


def calibrated_probabilities(raw, y_cal, y_val):
    logistic = LogisticRegression(C=1e6).fit(raw["calibration"].reshape(-1, 1), y_cal)
    isotonic = IsotonicRegression(out_of_bounds="clip").fit(raw["calibration"], y_cal)
    estimators = {
        "raw": raw,
        "platt": {key: logistic.predict_proba(p.reshape(-1, 1))[:, 1] for key, p in raw.items()},
        "isotonic": {key: isotonic.predict(p) for key, p in raw.items()},
    }
    choice = min(estimators, key=lambda key: brier_score_loss(y_val, estimators[key]["validation"]))
    return choice, estimators


def supervised(stages, cfg, extended):
    fitted = {}
    matrices = {}
    y_cal = stages["calibration"].label.to_numpy()
    y_val = stages["validation"].label.to_numpy()
    for name, (model, omitted) in candidates(cfg["seed"], extended).items():
        if omitted not in matrices:
            reduced = {key: frame.drop(columns=list(omitted)) for key, frame in stages.items()}
            pre = build_preprocessor(reduced["fit"]).fit(predictors(reduced["fit"]))
            matrices[omitted] = pre, {key: pre.transform(predictors(frame)) for key, frame in reduced.items()}
        pre, x = matrices[omitted]
        start = perf_counter()
        model.fit(x["fit"], stages["fit"].label)
        trained = perf_counter() - start
        probability = model.booster_.predict if name.startswith("lgbm") else lambda matrix: model.predict_proba(matrix)[:, 1]
        raw = {key: probability(x[key]) for key in VIEWS}
        chosen, variants = calibrated_probabilities(raw, y_cal, y_val)
        fitted[name] = {"model": model, "pre": pre, "omitted": omitted, "scores": variants[chosen],
                        "calibrator": chosen, "parameters": {
                            key: value for key, value in model.get_params().items()
                            if value is None or isinstance(value, (str, bool, int)) or
                            isinstance(value, float) and np.isfinite(value)
                        }, "reliability": {
                            method: {part: calibration(stages[part].label.to_numpy(), values[part])
                                     for part in ("validation", "test")}
                            for method, values in variants.items()
                        }, "efficiency": timed_inference(probability, (pre, model), x["test"], trained)}
    return fitted


def benign_percentile(values, reference):
    return np.searchsorted(np.sort(reference), values, side="left") / len(reference)


def reconstruction(model, matrix):
    limited = np.clip(matrix, -10, 10)
    return np.square(limited - model.predict(limited)).mean(axis=1)


def anomaly_models(stages, cfg, extended):
    normal = stages["fit"].loc[stages["fit"].label.eq(0)]
    pre = build_preprocessor(normal).fit(predictors(normal))
    x = {key: pre.transform(predictors(stages[key])) for key in VIEWS}
    base = pre.transform(predictors(normal))
    indices = np.random.default_rng(cfg["seed"]).permutation(len(base))
    subset = base[indices[:cfg["autoencoder_benign_cap"]]]
    configs = {
        "isolation": (IsolationForest(n_estimators=100, max_samples=512, n_jobs=4, random_state=cfg["seed"]), base, None),
        "autoencoder": (MLPRegressor(hidden_layer_sizes=(24, 8, 24), activation="tanh", max_iter=55,
                                     early_stopping=True, random_state=cfg["seed"]), np.clip(subset, -10, 10), "reconstruction"),
    }
    if extended:
        configs["one_class_svm"] = (OneClassSVM(gamma="scale", nu=.05), base[indices[:cfg["svm_benign_cap"]]], None)
    fitted = {}
    normal_cal = stages["calibration"].label.to_numpy() == 0
    for name, (model, train, objective) in configs.items():
        start = perf_counter()
        if objective == "reconstruction":
            model.fit(train, train)
            measure = lambda matrix: reconstruction(model, matrix)
        else:
            model.fit(train)
            measure = lambda matrix: -model.score_samples(matrix)
        elapsed = perf_counter() - start
        raw = {key: measure(x[key]) for key in VIEWS}
        fitted[name] = {"scores": {key: benign_percentile(raw[key], raw["calibration"][normal_cal]) for key in VIEWS},
                        "benign_fit_rows": len(train), "efficiency": timed_inference(measure, (pre, model), x["test"], elapsed)}
    return fitted


def combine(probability, anomaly, other_anomaly, y_fusion):
    inputs = {key: np.column_stack([probability[key], anomaly[key], entropy(probability[key]),
                                  np.abs(probability[key] - anomaly[key])]) for key in VIEWS}
    model = LogisticRegression(random_state=0).fit(inputs["fusion"], y_fusion)
    options = {
        "or": {key: np.maximum(probability[key], anomaly[key]) for key in VIEWS},
        "and": {key: np.minimum(probability[key], anomaly[key]) for key in VIEWS},
        "learned": {key: model.predict_proba(inputs[key])[:, 1] for key in VIEWS},
        "conditional": {
            key: np.maximum(probability[key], np.where((anomaly[key] >= .995) |
                            ((anomaly[key] >= .95) & (other_anomaly[key] >= .95)), anomaly[key], 0))
            for key in VIEWS
        },
    }
    for weight in (.25, .50, .75):
        options[f"weighted_{weight:g}"] = {key: weight * probability[key] + (1 - weight) * anomaly[key] for key in VIEWS}
    return options
