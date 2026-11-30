"""Reproduce the preserved results and train SentinelAI v1 from the same UNSW-NB15 files."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_recall_curve
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier

from src.evaluate import rule_baseline, scores
from src.preprocess import TARGETS, build_preprocessor, clean, load_raw, remove_duplicates
from src.sentinel import RELEASE, RESULTS, ROOT, aggregate_shap, anomaly_scores, classification, forest


SEED = 42
FAMILIES = ("Analysis", "Backdoor", "Fuzzers", "Reconnaissance")
ATTACK_GRID = np.asarray([0.05, 0.10, 0.15, *np.arange(0.20, 1.00, 0.025), 0.99])
EXPECTED = {"training": "e55caabaa6cd4a8f1c06a227bcfababc", "testing": "e0beea40262e46168cdb81476dbc27b4"}


def features(frame):
    return frame.drop(columns=TARGETS)


def feature_keys(frame):
    # Hash the cleaned model inputs, excluding ID, both targets and dropped sequence numbers.
    return pd.util.hash_pandas_object(features(frame), index=False)


def load_partition(part):
    path = ROOT / "data" / "raw" / f"UNSW_NB15_{part}-set.csv"
    if hashlib.md5(path.read_bytes()).hexdigest() != EXPECTED[part]:
        raise ValueError(f"Benchmark checksum mismatch for {path.name}")
    return clean(load_raw(path))


def partition(frame):
    groups = feature_keys(frame)
    splitter = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    train_index, validation_index = next(splitter.split(frame, frame["attack_cat"], groups))
    train, validation = frame.iloc[train_index], frame.iloc[validation_index]
    assert not feature_keys(train).isin(feature_keys(validation)).any()
    assert set(train["attack_cat"]) == set(validation["attack_cat"])
    return train, validation


def metrics(y, pred):
    tn, fp, fn, tp = [int(value) for value in confusion_matrix(y, pred, labels=[0, 1]).ravel()]
    measures = scores(y, pred)
    measures.update({"n": len(y), "tn": tn, "fp": fp, "fn": fn, "tp": tp,
                     "fpr": fp / max(tn + fp, 1), "macro_f1": f1_score(y, pred, average="macro", zero_division=0)})
    measures["low_prevalence"] = {}
    for prevalence in (0.001, 0.01, 0.05):
        positives = prevalence * measures["recall"]
        false_positives = (1 - prevalence) * measures["fpr"]
        measures["low_prevalence"][str(prevalence)] = {
            "precision": positives / (positives + false_positives) if positives + false_positives else None,
            "false_alerts_per_10000": 10_000 * false_positives,
        }
    return measures


def pick_modes(y, attack, anomaly):
    normal = anomaly[y == 0]
    entries = []
    for name, quantile in (("maximum", 0.95), ("balanced", 0.98), ("low", 0.995)):
        novel = float(np.quantile(normal, quantile, method="higher"))
        ranking = []
        for threshold in ATTACK_GRID:
            flags = (attack >= threshold) | (anomaly >= novel)
            result = metrics(y, flags)
            ranking.append((float(threshold), result))
        if name == "maximum":
            feasible = [x for x in ranking if x[1]["fpr"] <= 0.18]
            selected = max(feasible or ranking, key=lambda x: (x[1]["recall"], -x[1]["fpr"]))
        elif name == "balanced":
            eligible = [x for x in ranking if not entries or x[0] >= entries[-1][1]["attack"]]
            selected = max(eligible, key=lambda x: (x[1]["f1"], -x[1]["fpr"]))
        else:
            eligible = [x for x in ranking if x[0] >= entries[-1][1]["attack"]]
            feasible = [x for x in eligible if x[1]["fpr"] <= 0.03]
            selected = max(feasible, key=lambda x: (x[1]["recall"], -x[1]["fpr"])) if feasible else min(eligible, key=lambda x: x[1]["fpr"])
        threshold = selected[0]
        entries.append((name, {"attack": round(threshold, 6), "anomaly": novel,
                               "review": round(max(0.01, threshold - 0.08), 6),
                               "normal_validation_quantile": quantile}))
    return dict(entries)


def fit_bundle(train, validation):
    x_train, x_validation = features(train), features(validation)
    pre = build_preprocessor(train).fit(x_train)
    tx, vx = pre.transform(x_train), pre.transform(x_validation)
    started = perf_counter()
    model = forest().fit(tx, train["label"])
    training_s = perf_counter() - started
    normal = train[train["label"] == 0]
    normal_pre = build_preprocessor(normal).fit(features(normal))
    isolation = IsolationForest(n_estimators=120, max_samples=512, random_state=SEED, n_jobs=4)
    isolation.fit(normal_pre.transform(features(normal)))
    bands = {key: [float(x) for x in normal[key].quantile([.05, .5, .95])]
             for key in features(normal).select_dtypes("number")}
    bundle = {"pre": pre, "model": model, "normal_pre": normal_pre, "isolation": isolation,
              "normal_bands": bands}
    attack = model.predict_proba(vx)[:, 1]
    novelty = anomaly_scores(bundle, x_validation)
    bundle["modes"] = pick_modes(validation["label"].to_numpy(), attack, novelty)
    return bundle, tx, vx, training_s


def predicted(bundle, frame):
    x = features(frame)
    return bundle["model"].predict_proba(bundle["pre"].transform(x))[:, 1], anomaly_scores(bundle, x)


def outcomes(bundle, frame, attack, anomaly):
    y = frame["label"]
    return {"rule": metrics(y, rule_baseline(frame)), "modes": {
        name: {"supervised": metrics(y, attack >= limits["attack"]),
               "anomaly": metrics(y, anomaly >= limits["anomaly"]),
               "hybrid": metrics(y, (attack >= limits["attack"]) | (anomaly >= limits["anomaly"])),
               "review": int(((attack >= limits["review"]) & (attack < limits["attack"])
                             & (anomaly < limits["anomaly"])).sum())}
        for name, limits in bundle["modes"].items()}}


def pr_curve(y, attack):
    precision, recall, threshold = precision_recall_curve(y, attack)
    indices = np.unique(np.linspace(0, len(precision) - 1, min(len(precision), 161)).astype(int))
    return {"average_precision": float(average_precision_score(y, attack)),
            "points": [{"recall": float(recall[i]), "precision": float(precision[i]),
                        "threshold": float(threshold[i]) if i < len(threshold) else None} for i in indices]}


def legacy_audit(raw_train, test):
    original_train = remove_duplicates(raw_train)
    train, val = train_test_split(original_train, test_size=.20, stratify=original_train.attack_cat, random_state=SEED)
    model = joblib.load(ROOT / "models/best_model.joblib")
    model.n_jobs = 4
    pre = joblib.load(ROOT / "models/preprocessor.joblib")
    tx, vx, ex = (pre.transform(features(frame)) for frame in (train, val, test))
    audit = {}
    test_pred = model.predict(ex)
    for name, frame, prediction in (("validation", val, model.predict(vx)), ("test", test, test_pred)):
        audit[name] = {"forest": metrics(frame["label"], prediction),
                       "rule": metrics(frame["label"], rule_baseline(frame))}
    for name, row in pd.read_csv(ROOT / "reports/test_results.csv", index_col=0).iterrows():
        actual = audit["test"]["rule" if name == "Rule baseline" else "forest"]
        for key in ("accuracy", "precision", "recall", "f1"):
            assert np.isclose(row[key], actual[key], rtol=0, atol=1e-12)
    tree = DecisionTreeClassifier(max_depth=15, min_samples_leaf=20, random_state=SEED).fit(tx, train["label"])
    knn = KNeighborsClassifier(n_neighbors=11, n_jobs=4).fit(tx, train["label"])
    logistic = LogisticRegression(C=10, max_iter=2000).fit(tx, train["label"])
    validation_models = {"Random Forest": audit["validation"]["forest"], "Rule baseline": audit["validation"]["rule"],
                         "Decision Tree": metrics(val["label"], tree.predict(vx)),
                         "KNN": metrics(val["label"], knn.predict(vx)),
                         "Logistic Regression": metrics(val["label"], logistic.predict(vx))}
    audit["legacy_validation_models"] = validation_models
    audit["saved_max_abs_deltas"] = {}

    def verify(name, observed, levels=1):
        data = pd.read_csv(ROOT / "reports" / name, index_col=list(range(levels)))
        maximum = max(abs(row[key] - observed[label][key])
                      for label, row in data.iterrows() for key in ("accuracy", "precision", "recall", "f1"))
        audit["saved_max_abs_deltas"][name] = float(maximum)

    verify("model_comparison_validation.csv", validation_models)
    keep = [i for i, key in enumerate(pre.get_feature_names_out()) if key.split("__")[-1]
            not in {"sttl", "dttl", "ct_state_ttl"}]
    ttl_forest = forest().fit(tx[:, keep], train["label"])
    ttl_tree = DecisionTreeClassifier(max_depth=15, min_samples_leaf=20, random_state=SEED).fit(tx[:, keep], train["label"])
    verify("experiment_ttl.csv", {
        ("Random Forest", "with TTL"): validation_models["Random Forest"],
        ("Decision Tree", "with TTL"): validation_models["Decision Tree"],
        ("Random Forest", "without TTL"): metrics(val["label"], ttl_forest.predict(vx[:, keep])),
        ("Decision Tree", "without TTL"): metrics(val["label"], ttl_tree.predict(vx[:, keep])),
    }, levels=2)
    merged = raw_train.merge(val.drop_duplicates(), how="left", indicator=True)
    with_duplicates = merged[merged["_merge"] == "left_only"].drop(columns="_merge")
    dup_pre = build_preprocessor(with_duplicates)
    dup_model = forest().fit(dup_pre.fit_transform(features(with_duplicates)), with_duplicates["label"])
    duplicate_test = metrics(test["label"], dup_model.predict(dup_pre.transform(features(test))))
    verify("experiment_duplicates.csv", {"deduplicated (our choice)": validation_models["Random Forest"],
           "with duplicates": metrics(val["label"], dup_model.predict(dup_pre.transform(features(val))))})
    verify("experiments_test.csv", {"Selected model (dedup, with TTL)": audit["test"]["forest"],
           "A: without TTL features": metrics(test["label"], ttl_forest.predict(ex[:, keep])),
           "B: trained with duplicates": duplicate_test})
    cats = pd.DataFrame({"cat": test.attack_cat, "label": test.label, "forest": test_pred, "rule": rule_baseline(test)})
    family_scores = cats.groupby("cat").apply(
        lambda g: pd.Series({"flows": len(g), "Random Forest": 100 * (g.forest == g.label).mean(),
                             "Rule": 100 * (g.rule == g.label).mean()}), include_groups=False)
    saved_family = pd.read_csv(ROOT / "reports/detection_by_category_test.csv", index_col="cat")
    assert np.allclose(saved_family, family_scores.loc[saved_family.index, saved_family.columns])
    legacy_importance = pd.Series(model.feature_importances_, index=pre.get_feature_names_out()).rename(
        index=lambda key: key.split("__", 1)[-1])
    saved_importance = pd.read_csv(ROOT / "reports/feature_importance.csv", index_col=0)["importance"]
    audit["saved_max_abs_deltas"]["feature_importance.csv"] = float(
        (saved_importance - legacy_importance.reindex(saved_importance.index)).abs().max())
    audit["raw_rule_train"] = metrics(raw_train["label"], rule_baseline(raw_train))
    audit["legacy_partition"] = {"train_rows": len(train), "validation_rows": len(val),
                                 "validation_overlap_rows": int(feature_keys(val).isin(feature_keys(train)).sum()),
                                 "test_overlap_with_official_train": int(feature_keys(test).isin(feature_keys(raw_train)).sum()),
                                 "conflicting_binary_feature_groups": int(raw_train.groupby(feature_keys(raw_train))["label"].nunique().gt(1).sum()),
                                 "label_aware_exact_duplicates": len(raw_train) - len(remove_duplicates(raw_train))}
    saved = pd.read_csv(ROOT / "reports/multiclass_f1_test.csv", index_col=0)
    multi = {}
    for variant, weight in (("Random Forest", None), ("Random Forest (balanced classes)", "balanced_subsample")):
        classifier = forest().set_params(class_weight=weight).fit(tx, train.attack_cat)
        pred = classifier.predict(ex)
        per_family = f1_score(test.attack_cat, pred, labels=saved.index, average=None, zero_division=0)
        multi[variant] = {"macro_f1": float(per_family.mean()),
                          "per_family": dict(zip(saved.index, [float(x) for x in per_family])),
                          "max_abs_saved_difference": float(np.abs(per_family - saved[variant]).max())}
    audit["multiclass_rerun"] = multi
    return audit


def comparison(tr, va, tx, vx, bundle, rf_time):
    from xgboost import XGBClassifier

    models = {
        "Random Forest": bundle["model"],
        "XGBoost": XGBClassifier(n_estimators=200, max_depth=6, learning_rate=.10, tree_method="hist",
                                random_state=SEED, n_jobs=4, eval_metric="logloss"),
        "Decision Tree": DecisionTreeClassifier(min_samples_leaf=5, random_state=SEED),
        "KNN": KNeighborsClassifier(n_neighbors=7, algorithm="brute", n_jobs=4),
        "Logistic Regression": LogisticRegression(C=1, max_iter=1000, random_state=SEED),
    }
    result = {}
    for name, model in models.items():
        print("Comparing", name, flush=True)
        started = perf_counter()
        if name != "Random Forest":
            model.fit(tx, tr["label"])
        train_time = rf_time if name == "Random Forest" else perf_counter() - started
        started = perf_counter()
        score = model.predict_proba(vx)[:, 1]
        pred_time = perf_counter() - started
        result[name] = {**metrics(va["label"], score >= .5), "train_seconds": train_time,
                        "batch_predict_ms_per_flow": 1000 * pred_time / len(va),
                        "average_precision": float(average_precision_score(va["label"], score))}
    result["Rule baseline"] = metrics(va["label"], rule_baseline(va))
    return result


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sample_rows(frame, n, seed):
    return frame.sample(n=min(n, len(frame)), random_state=seed).to_dict(orient="records")


def main():
    RELEASE.mkdir(exist_ok=True, parents=True)
    RESULTS.mkdir(exist_ok=True, parents=True)
    raw_train, test = load_partition("training"), load_partition("testing")
    strict = test.loc[~feature_keys(test).isin(feature_keys(raw_train))].copy()
    assert not feature_keys(strict).isin(feature_keys(raw_train)).any()
    print("Rerunning original saved-model metrics and multiclass models", flush=True)
    legacy = legacy_audit(raw_train, test)
    save_json(RESULTS / "legacy_audit.json", legacy)
    train, validation = partition(remove_duplicates(raw_train))
    print("Fitting grouped Random Forest and normal-only Isolation Forest", flush=True)
    bundle, tx, vx, rf_time = fit_bundle(train, validation)
    joblib.dump(bundle, RELEASE / "full.joblib", compress=3)
    models = comparison(train, validation, tx, vx, bundle, rf_time)
    attack_val, novelty_val = predicted(bundle, validation)
    attack_test, novelty_test = predicted(bundle, test)
    attack_strict, novelty_strict = predicted(bundle, strict)
    grid = [{"threshold": round(float(t), 6),
             **metrics(validation["label"], attack_val >= t)} for t in ATTACK_GRID]
    permutation = np.random.default_rng(SEED).permutation(len(vx))[:160]
    explainer = shap.TreeExplainer(bundle["model"], feature_perturbation="tree_path_dependent")
    print("Measuring global SHAP", flush=True)
    attributions = explainer.shap_values(vx[permutation])[:, :, 1]
    columns = bundle["pre"].get_feature_names_out()
    values = pd.DataFrame([aggregate_shap(columns, row) for row in attributions])
    importance = [{"feature": name, "importance": float(value)} for name, value in values.abs().mean().sort_values(ascending=False).items()]
    scenarios = {
        "normal": {"name": "Normal campus traffic", "profile": "full", "rows": sample_rows(strict[strict.label == 0], 24, 42)},
        "known": {"name": "Known benchmark attack", "profile": "full",
                  "rows": sample_rows(strict[strict.attack_cat == "Generic"], 16, 43)},
        "mixed": {"name": "Mixed benchmark traffic", "profile": "full", "rows": []},
    }
    mixed = pd.concat([strict[strict.label == 0].sample(48, random_state=44),
                       strict[strict.label == 1].sample(12, random_state=45)])
    scenarios["mixed"]["rows"] = sample_rows(mixed, len(mixed), 46)
    held_out, rescue_options, fitted = [], [], {}
    for i, family in enumerate(FAMILIES):
        print("Holding out", family, flush=True)
        # Remove the family AND feature-identical peers before fitting preprocessors or thresholds.
        family_keys = feature_keys(raw_train[raw_train.attack_cat == family])
        subset = raw_train.loc[~feature_keys(raw_train).isin(family_keys)]
        tr, va = partition(remove_duplicates(subset))
        assert family not in set(tr.attack_cat) | set(va.attack_cat)
        alternative, _, _, _ = fit_bundle(tr, va)
        evaluation = strict.loc[(strict.label == 0) | (strict.attack_cat == family)]
        score, anomaly = predicted(alternative, evaluation)
        limits = alternative["modes"]["balanced"]
        y = evaluation["label"].to_numpy() == 1
        rescued = y & (score < limits["attack"]) & (anomaly >= limits["anomaly"])
        false_extra = ~y & (score < limits["attack"]) & (anomaly >= limits["anomaly"])
        family_result = {"family": family, "attack_n": int(y.sum()), "normal_n": int((~y).sum()),
                         "rows_purged": len(raw_train) - len(subset), "train_n": len(tr), "validation_n": len(va),
                         "thresholds": limits, "rescued": int(rescued.sum()), "extra_false_alarms": int(false_extra.sum()),
                         **outcomes(alternative, evaluation, score, anomaly)["modes"]["balanced"]}
        held_out.append(family_result)
        fitted[family] = alternative
        if rescued.any():
            rescue_options.append((float(rescued.sum() / y.sum()), family, evaluation.iloc[np.flatnonzero(rescued)]))
    if rescue_options:
        gain, selected, candidates = max(rescue_options, key=lambda option: option[0])
        demo_rows = sample_rows(candidates, 5, SEED)
        demo_note = f"Illustrative selection of anomaly-only detections. Benchmark recall gain {gain:.2%}."
    else:
        selected = FAMILIES[0]
        demo_rows = sample_rows(strict[strict.attack_cat == selected], 5, SEED)
        demo_note = "Random held-out examples. The measured folds did not yield anomaly-only detections."
    joblib.dump(fitted[selected], RELEASE / "heldout.joblib", compress=3)
    scenarios["unfamiliar"] = {"name": f"Held-out {selected}", "profile": "heldout", "rows": demo_rows,
                               "note": demo_note, "family": selected}
    for key, family in (("challenge-normal", "Normal"), ("challenge-known", "Generic"),
                        ("challenge-unfamiliar", selected)):
        scenarios[key] = {"name": f"Jury challenge · {key.split('-')[1]}", "challenge": True,
                          "profile": "heldout" if key.endswith("unfamiliar") else "full",
                          "rows": sample_rows(strict[strict.attack_cat == family], 1, 84)}
    rf = models["Random Forest"]
    xgb = models["XGBoost"]
    strong_xgb = xgb["f1"] >= rf["f1"] + .01 and xgb["fpr"] <= rf["fpr"] and xgb["batch_predict_ms_per_flow"] <= 2 * rf["batch_predict_ms_per_flow"]
    if strong_xgb:
        print("XGBoost meets the performance screen. Retained Random Forest pending a like-for-like robustness and explainability study.", flush=True)
    evidence = {
        "version": "sentinel-v1", "seed": SEED, "original": legacy,
        "data": {"official_train": len(raw_train), "official_test": len(test), "strict_test": len(strict),
                 "grouped_train": len(train), "grouped_validation": len(validation),
                 "grouped_validation_overlap": 0, "official_test_attacks": int(test.label.sum()),
                 "strict_test_attacks": int(strict.label.sum()), "training_sha256": hashlib.sha256(
                     (ROOT / "data/raw/UNSW_NB15_training-set.csv").read_bytes()).hexdigest()},
        "model_comparison": models, "xgboost_met_performance_screen": strong_xgb,
        "thresholds": bundle["modes"], "threshold_grid": grid,
        "validation": outcomes(bundle, validation, attack_val, novelty_val),
        "official": outcomes(bundle, test, attack_test, novelty_test),
        "strict": outcomes(bundle, strict, attack_strict, novelty_strict),
        "pr": {"validation": pr_curve(validation["label"], attack_val), "official": pr_curve(test["label"], attack_test),
               "strict": pr_curve(strict["label"], attack_strict)},
        "shap": {"sample_n": len(permutation), "partition": "grouped validation", "importance": importance},
        "held_out": held_out, "demo": {"family": selected, "selection": demo_note},
        "hardware": {"platform": platform.platform(), "python": platform.python_version()},
    }
    save_json(RESULTS / "evaluation.json", evidence)
    save_json(RELEASE / "replay.json", scenarios)
    save_json(RELEASE / "manifest.json", {"version": "sentinel-v1", "seed": SEED, "sklearn": "1.6.1",
                                         "profiles": {"full": "full.joblib", "heldout": "heldout.joblib"},
                                         "heldout_family": selected, "checksums_sha256": {
                                             file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                                             for file in RELEASE.iterdir() if file.name != "manifest.json"}})
    print("Wrote", RESULTS / "evaluation.json", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--legacy-only", action="store_true", help="Reproduce the original model and experiment evidence")
    if cli.parse_args().legacy_only:
        RESULTS.mkdir(exist_ok=True, parents=True)
        save_json(RESULTS / "legacy_audit.json", legacy_audit(load_partition("training"), load_partition("testing")))
    else:
        main()
