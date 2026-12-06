"""Checked input partitions and predictor-grouped development splits."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from src.preprocess import TARGETS, clean, load_raw, remove_duplicates


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {"training": "e55caabaa6cd4a8f1c06a227bcfababc", "testing": "e0beea40262e46168cdb81476dbc27b4"}


def predictors(frame):
    return frame.drop(columns=TARGETS)


def signatures(frame):
    return pd.util.hash_pandas_object(predictors(frame), index=False)


def inputs(root):
    frames, hashes = {}, {}
    for name, check in EXPECTED.items():
        path = root / f"UNSW_NB15_{name}-set.csv"
        content = path.read_bytes()
        if hashlib.md5(content).hexdigest() != check:
            raise ValueError(f"Benchmark checksum mismatch for {path.name}")
        hashes[name] = hashlib.sha256(content).hexdigest()
        frames[name] = clean(load_raw(path))
    return frames["training"], frames["testing"], hashes


def development(frame, held_out, seed, folds):
    eligible = frame.loc[frame.attack_cat.ne(held_out)]
    groups = signatures(eligible).to_numpy()
    # Stratify predictor groups by their most frequent remaining family. Keep
    # every copy, including conflicting labels, in the same development fold.
    counts = pd.DataFrame({"group": groups, "family": eligible.attack_cat.to_numpy()})
    representatives = (counts.groupby(["group", "family"]).size().rename("rows").reset_index()
                       .sort_values("rows", ascending=False, kind="stable").drop_duplicates("group"))
    rng = np.random.default_rng(seed)
    assignment = {}
    for _, rows in representatives.groupby("family", sort=True):
        keys = rng.permutation(rows["group"].to_numpy())
        assignment.update(zip(keys, (rng.permutation(folds)[np.arange(len(keys)) % folds]), strict=True))
    fold = pd.Series(groups).map(assignment).to_numpy()
    stages = dict(zip(("calibration", "fusion", "validation"),
                      (eligible.iloc[fold == index] for index in range(3)), strict=True))
    stages["fit"] = remove_duplicates(eligible.iloc[fold >= 3])
    if any(stage.label.nunique() != 2 for stage in stages.values()):
        raise ValueError("Every development stage needs both binary labels")
    return stages
