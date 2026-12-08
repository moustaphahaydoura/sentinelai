"""Training-only base models and group-cross-fitted logistic fusion."""
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from research.protocol import assert_disjoint
from research.v2_policy import fusion_features
from src.preprocess import build_preprocessor, TARGETS
from src.sentinel import forest


def inputs(frame):
    return frame.drop(columns=TARGETS, errors="ignore")


def fit_base(frame):
    if set(frame.label.unique()) != {0, 1}:
        raise ValueError("Base fitting requires both binary classes")
    pre = build_preprocessor(frame).fit(inputs(frame))
    model = forest().fit(pre.transform(inputs(frame)), frame.label)
    model.n_jobs = 1
    normal = frame.loc[frame.label == 0]
    normal_pre = build_preprocessor(normal).fit(inputs(normal))
    isolation = IsolationForest(n_estimators=120, max_samples=512, random_state=42, n_jobs=4)
    isolation.fit(normal_pre.transform(inputs(normal)))
    return {"pre": pre, "model": model, "normal_pre": normal_pre, "isolation": isolation}


def base_scores(bundle, frame):
    x = inputs(frame).loc[:, bundle["pre"].feature_names_in_]
    attack = bundle["model"].predict_proba(bundle["pre"].transform(x))[:, 1]
    anomaly = -bundle["isolation"].score_samples(bundle["normal_pre"].transform(x))
    if not np.isfinite(attack).all() or not np.isfinite(anomaly).all():
        raise ValueError("Invalid base scores")
    return attack, anomaly


def row_digest(rows):
    return sha256(np.asarray(rows, dtype="<i8").tobytes()).hexdigest()


def crossfit(frame, rows, groups, cache, stamp, log=print, fit_fn=fit_base, score_fn=base_scores):
    """Only the supplied fitting rows can enter base-model or meta-model training."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    rows, groups = np.asarray(rows, dtype=int), np.asarray(groups)
    identity = {"stamp": stamp, "row_sha256": row_digest(rows), "folds": 3,
                "group_sha256": sha256(groups[rows].astype("<u8").tobytes()).hexdigest()}
    metadata = cache / "identity.json"
    if metadata.exists() and json.loads(metadata.read_text()) != identity:
        raise ValueError("Cross-fit cache belongs to another fitting role or recipe")
    metadata.write_text(json.dumps(identity, indent=2))
    attack, novelty = np.full(len(rows), np.nan), np.full(len(rows), np.nan)
    audits, coverage = [], np.zeros(len(rows), dtype=np.int8)
    splitter = GroupKFold(n_splits=3)
    for fold, (tr, va) in enumerate(splitter.split(rows, groups=groups[rows])):
        train_rows, held_rows = rows[tr], rows[va]
        assert_disjoint(groups, train_rows, held_rows)
        path = cache / f"fold_{fold}.npz"
        if path.exists():
            saved = np.load(path)
            if not np.array_equal(saved["held_rows"], held_rows) or not np.array_equal(saved["train_rows"], train_rows):
                raise ValueError("Cross-fit membership changed")
            a, n = saved["attack"], saved["anomaly"]
        else:
            log(f"meta cross-fit {fold + 1}/3: fit {len(tr):,}, predict unseen {len(va):,}")
            bundle = fit_fn(frame.iloc[train_rows])
            a, n = score_fn(bundle, frame.iloc[held_rows])
            np.savez_compressed(path, train_rows=train_rows, held_rows=held_rows, attack=a, anomaly=n)
            del bundle
        if len(a) != len(va) or not np.isfinite(a).all() or not np.isfinite(n).all():
            raise ValueError("Incomplete or invalid OOF scores")
        attack[va], novelty[va], coverage[va] = a, n, coverage[va] + 1
        audits.append({"fold": fold, "fit_rows": len(tr), "held_rows": len(va),
                       "fit_row_sha256": row_digest(train_rows), "held_row_sha256": row_digest(held_rows),
                       "cross_role_group_overlap": 0})
    if not np.all(coverage == 1):
        raise ValueError("Each fitting row must receive exactly one unseen-base prediction")
    return attack, novelty, {"identity": identity, "folds": audits, "oof_rows": len(rows),
                            "coverage_min": int(coverage.min()), "coverage_max": int(coverage.max()),
                            "scope": "Each RF/IF and both preprocessors fit only on inner base-training groups; the meta row and all threshold/outer rows are excluded."}


def fit_fusion(attack_oof, novelty_oof, labels):
    features = fusion_features(attack_oof, novelty_oof)
    if len(features) != len(labels):
        raise ValueError("Meta training scores and fitting labels must align")
    model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, random_state=42))
    model.fit(features, labels)
    return model


def fusion_scores(model, attack, novelty):
    return model.predict_proba(fusion_features(attack, novelty))[:, 1]
