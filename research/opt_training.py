"""Development-only estimators, feature ablations and normal-only context IFs."""
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold
from xgboost import XGBClassifier

from research.protocol import assert_disjoint
from src.preprocess import CATEGORICAL, SKEWED, TARGETS, MIN_CATEGORY_COUNT

GROUPS = {
    "ttl": ["sttl", "dttl", "ct_state_ttl"],
    "context_counts": ["ct_srv_src", "ct_dst_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm", "ct_dst_src_ltm", "ct_src_ltm", "ct_srv_dst"],
    "volume": ["spkts", "dpkts", "sbytes", "dbytes", "sload", "dload", "sloss", "dloss", "smean", "dmean", "swin", "dwin"],
    "timing": ["dur", "rate", "sinpkt", "dinpkt", "sjit", "djit", "tcprtt", "synack", "ackdat"],
    "categorical": ["proto", "service", "state"],
    "application": ["trans_depth", "response_body_len", "is_ftp_login", "ct_ftp_cmd", "ct_flw_http_mthd", "is_sm_ips_ports"],
}
RF_GRID = [
    {"id": "rf_v1", "type": "rf", "n_estimators": 200, "max_depth": 20},
    {"id": "rf_deep", "type": "rf", "n_estimators": 300, "max_depth": None, "max_features": .5},
    {"id": "rf_leaf2", "type": "rf", "n_estimators": 200, "max_depth": 20, "min_samples_leaf": 2, "max_features": .5, "max_samples": .85},
    {"id": "rf_regularized", "type": "rf", "n_estimators": 200, "max_depth": 12, "min_samples_leaf": 5, "ccp_alpha": 1e-5},
    {"id": "rf_balanced", "type": "rf", "n_estimators": 200, "max_depth": 20, "min_samples_leaf": 2, "class_weight": "balanced_subsample"},
    {"id": "rf_fuzzer_weight", "type": "rf", "n_estimators": 200, "max_depth": 20, "min_samples_leaf": 2, "max_features": .5, "fuzzer_weight": 2.},
]
XGB_GRID = [
    {"id": "xgb_depth4", "type": "xgb", "n_estimators": 250, "max_depth": 4, "learning_rate": .08, "min_child_weight": 5, "reg_lambda": 5},
    {"id": "xgb_depth6", "type": "xgb", "n_estimators": 400, "max_depth": 6, "learning_rate": .05, "min_child_weight": 5, "gamma": .1, "reg_lambda": 5},
    {"id": "xgb_regularized", "type": "xgb", "n_estimators": 300, "max_depth": 3, "learning_rate": .08, "min_child_weight": 10, "reg_alpha": .5, "reg_lambda": 10},
]
IF_GRID = [
    {"id": "if_v1", "features": "all", "n_estimators": 120, "max_samples": 512},
    {"id": "if_small", "features": "all", "n_estimators": 200, "max_samples": 256},
    {"id": "if_large", "features": "all", "n_estimators": 200, "max_samples": 1024},
    {"id": "if_subspace", "features": "all", "n_estimators": 200, "max_samples": 2048, "max_features": .75},
    {"id": "if_no_ttl", "features": "drop_ttl", "n_estimators": 200, "max_samples": 1024},
    {"id": "if_behavior", "features": "behavior", "n_estimators": 200, "max_samples": 1024},
    {"id": "if_numeric", "features": "numeric_behavior", "n_estimators": 200, "max_samples": 512},
    {"id": "if_protocol", "features": "behavior", "n_estimators": 200, "max_samples": 512, "context": "proto"},
    {"id": "if_service", "features": "behavior", "n_estimators": 200, "max_samples": 512, "context": "service"},
]
ABLATIONS = ["drop_" + group for group in GROUPS] + ["ttl_only"]


def columns(frame, feature_set="all"):
    all_features = [c for c in frame if c not in TARGETS]
    if feature_set == "all": selected = all_features
    elif feature_set.startswith("drop_"): selected = [c for c in all_features if c not in GROUPS[feature_set[5:]]]
    elif feature_set == "ttl_only": selected = GROUPS["ttl"]
    elif feature_set in {"behavior", "numeric_behavior"}:
        keep = GROUPS["volume"] + GROUPS["timing"] + ([] if feature_set == "numeric_behavior" else GROUPS["categorical"])
        selected = [c for c in all_features if c in keep]
    else: raise ValueError("Unknown feature set")
    if not selected or set(selected) & set(TARGETS): raise ValueError("Invalid feature set")
    return selected


def preprocessor(frame, selected):
    cats = [c for c in CATEGORICAL if c in selected]
    skew = [c for c in SKEWED if c in selected]
    regular = [c for c in selected if c not in cats + skew]
    return ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=MIN_CATEGORY_COUNT, sparse_output=False), cats),
        ("skewed", make_pipeline(FunctionTransformer(np.log1p, feature_names_out="one-to-one"), StandardScaler()), skew),
        ("num", StandardScaler(), regular),
    ])


def fit_supervised(frame, spec, feature_set="all"):
    selected = columns(frame, feature_set)
    pre = preprocessor(frame, selected).fit(frame[selected])
    params = {k: v for k, v in spec.items() if k not in {"id", "type", "fuzzer_weight"}}
    if spec["type"] == "rf": model = RandomForestClassifier(**params, random_state=42, n_jobs=4)
    else: model = XGBClassifier(**params, subsample=.8, colsample_bytree=.8, objective="binary:logistic", tree_method="hist", eval_metric="logloss", random_state=42, n_jobs=4)
    weights = np.where(frame.attack_cat == "Fuzzers", spec.get("fuzzer_weight", 1.), 1.)
    model.fit(pre.transform(frame[selected]), frame.label, sample_weight=weights)
    if spec["type"] == "rf": model.n_jobs = 1
    return {"pre": pre, "model": model, "columns": selected, "spec": spec, "feature_set": feature_set}


def supervised_scores(bundle, frame):
    return bundle["model"].predict_proba(bundle["pre"].transform(frame[bundle["columns"]]))[:, 1]


def nested_roles(frame, fitting, groups, outer):
    fitting = np.asarray(fitting, int)
    splitter = StratifiedGroupKFold(3, shuffle=True, random_state=20261208)
    roles = []
    for inner, (pool, validation) in enumerate(splitter.split(fitting, frame.iloc[fitting].attack_cat, groups[fitting])):
        splitter2 = GroupShuffleSplit(n_splits=1, test_size=.2, random_state=202612080 + 10*outer + inner)
        a, b = next(splitter2.split(pool, groups=groups[fitting[pool]]))
        tr, ca, va = fitting[pool[a]], fitting[pool[b]], fitting[validation]
        assert_disjoint(groups, tr, ca, va)
        roles.append({"fit": tr, "calibrate": ca, "validation": va})
    return roles


def fit_if(frame, spec, min_context=400):
    normal = frame.loc[frame.label == 0]
    selected = columns(frame, spec["features"])
    def single(rows):
        pre = preprocessor(rows, selected).fit(rows[selected])
        params = {k: spec[k] for k in ("n_estimators", "max_samples", "max_features") if k in spec}
        model = IsolationForest(**params, random_state=42, n_jobs=4).fit(pre.transform(rows[selected]))
        return {"pre": pre, "model": model}
    bundle = {"global": single(normal), "local": {}, "columns": selected, "spec": spec, "normal_fit_rows": len(normal)}
    context = spec.get("context")
    if context:
        counts = normal[context].value_counts()
        for key in counts[counts >= min_context].head(8).index:
            bundle["local"][str(key)] = single(normal.loc[normal[context] == key])
    return bundle


def raw_if(single, frame, selected):
    return -single["model"].score_samples(single["pre"].transform(frame[selected]))


def calibrate_if(bundle, calibration, min_reference=100):
    """Only calibration-role normal rows define empirical normal ranks."""
    normal = calibration.loc[calibration.label == 0]
    result = {"global": np.sort(raw_if(bundle["global"], normal, bundle["columns"])), "local": {}}
    context = bundle["spec"].get("context")
    for key, model in bundle["local"].items():
        rows = normal.loc[normal[context] == key]
        if len(rows) >= min_reference:
            result["local"][key] = np.sort(raw_if(model, rows, bundle["columns"]))
    if not len(result["global"]): raise ValueError("Normal calibration reference required")
    return result


def normal_rank(reference, raw):
    return np.searchsorted(reference, raw, side="right") / len(reference)


def if_scores(bundle, reference, frame):
    result = normal_rank(reference["global"], raw_if(bundle["global"], frame, bundle["columns"]))
    context = bundle["spec"].get("context")
    for key, values in reference["local"].items():
        mask = frame[context].to_numpy() == key
        if mask.any(): result[mask] = normal_rank(values, raw_if(bundle["local"][key], frame.loc[mask], bundle["columns"]))
    return result
