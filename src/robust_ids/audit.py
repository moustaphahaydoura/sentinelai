"""Historical reproduction, error slices, score drift and grouped explanations."""
import joblib
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp
from sklearn.model_selection import train_test_split

from src.evaluate import rule_baseline
from src.preprocess import CATEGORICAL, remove_duplicates
from src.robust_ids.data import ROOT, predictors, signatures
from src.robust_ids.metrics import summarize
from src.sentinel import aggregate_shap


def slices(frame, alert):
    normal = frame.label.eq(0)
    records = frame.loc[normal, CATEGORICAL].assign(false_alert=alert[normal.to_numpy()])
    return {
        name: [{"pattern": str(value), "benign": int(row["count"]), "false_alerts": int(row["sum"]),
                "fpr": float(row["mean"])}
               for value, row in records.groupby(name).false_alert.agg(["count", "sum", "mean"])
               .sort_values(["sum", "count"], ascending=False).iterrows()]
        for name in CATEGORICAL
    }


def historical(train, test, overlap):
    pre = joblib.load(ROOT / "models/preprocessor.joblib")
    model = joblib.load(ROOT / "models/best_model.joblib")
    model.n_jobs = 4
    unique = remove_duplicates(train)
    legacy_fit, validation = train_test_split(unique, test_size=.20, stratify=unique.attack_cat, random_state=42)
    measures = {}
    for key, rows in (("training", legacy_fit), ("validation", validation), ("test", test)):
        p = model.predict_proba(pre.transform(predictors(rows)))[:, 1]
        alert = p > .5
        measures[key] = {
            "attack_prevalence": float(rows.label.mean()), "forest": summarize(rows.label, alert),
            "rule": summarize(rows.label, rule_baseline(rows)), "benign_slices": slices(rows, alert),
        }
    p = model.predict_proba(pre.transform(predictors(test)))[:, 1]
    benign = test.label.eq(0).to_numpy()
    fp, tn = benign & (p > .5), benign & (p <= .5)
    differences = [
        {"feature": feature, "fp_median": float(test.loc[fp, feature].median()),
         "tn_median": float(test.loc[tn, feature].median()),
         "test_benign_vs_validation_ks": float(ks_2samp(test.loc[benign, feature],
                                                       validation.loc[validation.label.eq(0), feature]).statistic),
         "fp_vs_tn_ks": float(ks_2samp(test.loc[fp, feature], test.loc[tn, feature]).statistic)}
        for feature in predictors(test).select_dtypes("number")
    ]
    measures["analyzed_features"] = sorted(differences, key=lambda row: -row["fp_vs_tn_ks"])
    measures["false_alert_vote_quartiles"] = np.quantile(p[fp], [.25, .5, .75]).tolist()
    measures["false_alert_vote_ge_90"] = int((p[fp] >= .9).sum())
    measures["overlap"] = {
        "train_record_duplicates": len(train) - len(unique),
        "legacy_validation_shared_predictor_rows": int(signatures(validation).isin(signatures(legacy_fit)).sum()),
        "official_test_shared_predictor_rows": int(overlap.sum()),
        "strict_test_rows": int((~overlap).sum()),
        "conflicting_training_label_groups": int(train.groupby(signatures(train)).label.nunique().gt(1).sum()),
    }
    stored = pd.read_csv(ROOT / "reports/test_results.csv", index_col=0).loc["Random Forest"]
    if measures["test"]["forest"]["fp"] != stored["false alarms"] or not np.isclose(
            measures["test"]["forest"]["f1"], stored["f1"], atol=1e-12, rtol=0):
        raise ValueError("The preserved Random Forest results failed to reproduce")
    return measures


def shift_index(reference, current):
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, 11)))
    bounds = np.r_[-np.inf, edges[:-1] if len(edges) > 1 else edges, np.nextafter(edges[-1], np.inf), np.inf]
    counts = [np.histogram(values, bins=bounds)[0] + .5 for values in (reference, current)]
    expected, observed = [items / items.sum() for items in counts]
    return float(((observed - expected) * np.log(observed / expected)).sum())


def drift(stages, p, anomaly, threshold, seed):
    val, test = stages["validation"], stages["test"]
    columns = ("sttl", "sbytes", "rate")
    order = np.random.default_rng(seed).permutation(len(test))
    reference = {key: val[key].to_numpy() for key in columns}
    reference.update(attack_probability=p["validation"], anomaly_percentile=anomaly["validation"])
    current = {key: test[key].to_numpy() for key in columns}
    current.update(attack_probability=p["test"], anomaly_percentile=anomaly["test"])
    blocks = []
    for part, indices in [("validation_reference", np.arange(len(val))),
                          *((f"test_window_{i + 1}", ix) for i, ix in enumerate(np.array_split(order, 5)))]:
        ref = part == "validation_reference"
        matrix = reference if ref else current
        rows = val if ref else test
        predicted = p["validation" if ref else "test"][indices] >= (threshold if threshold is not None else np.inf)
        shifts = {key: shift_index(reference[key], matrix[key][indices]) for key in reference}
        blocks.append({"window": part, "rows": len(indices), "psi": shifts,
                       "data_shift_warning": any(value > .25 for value in shifts.values()),
                       "labeled_metrics": summarize(rows.label.to_numpy()[indices], predicted)})
    return blocks


def explanations(entry, rows, indices):
    import shap

    if not len(indices):
        return {}
    selected = rows.iloc[indices]
    inputs = predictors(selected.drop(columns=list(entry["omitted"])))
    explainer = shap.TreeExplainer(entry["model"])
    values = np.asarray(explainer.shap_values(entry["pre"].transform(inputs), check_additivity=False))
    if values.ndim == 3:
        values = values[:, :, 1]
    names = entry["pre"].get_feature_names_out()
    return {int(index): aggregate_shap(names, effects) for index, effects in zip(indices, values, strict=True)}
