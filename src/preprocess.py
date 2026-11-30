"""
preprocess.py — shared loading, cleaning and preprocessing for the UNSW-NB15 project.

Every notebook / script in the project (and the final demo app) imports from
here, so the whole team uses EXACTLY the same cleaning steps.

    from src.preprocess import load_raw, clean, build_preprocessor, split_xy

Two kinds of steps:
  * clean()              -> fixed rules, learns nothing from the data.
                            Safe to apply to train and test separately.
  * build_preprocessor() -> encoders/scalers that LEARN from data
                            (categories, means, std devs).
                            Fit on TRAINING data only, then transform val/test.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

CATEGORICAL = ["proto", "service", "state"]
TARGETS = ["attack_cat", "label"]          # label: 0 = Normal, 1 = Attack

# Columns removed during cleaning (reasons are shown in the notebook):
#   id           -> just the row number. The files are sorted Normal-first, so a
#                   model could "learn" the row number instead of the traffic
#                   (data leakage).
#   stcpb, dtcpb -> TCP initial sequence numbers: random by design, pure noise.
DROP_COLUMNS = ["id", "stcpb", "dtcpb"]

# Columns documented as 0/1 flags that contain a few larger values.
BINARY_FLAGS = ["is_ftp_login", "is_sm_ips_ports"]

# Strongly right-skewed columns (skewness > 2 on the training set).
# log1p squashes huge values (sbytes goes up to 13 million) so distance-based
# models (KNN) and Logistic Regression are not dominated by a few extreme flows.
# Tree models are unaffected either way.
SKEWED = [
    "dur", "spkts", "dpkts", "sbytes", "dbytes", "rate", "sload", "dload",
    "sloss", "dloss", "sinpkt", "dinpkt", "sjit", "djit", "tcprtt", "synack",
    "ackdat", "smean", "dmean", "trans_depth", "response_body_len",
    "ct_flw_http_mthd", "ct_src_dport_ltm", "ct_dst_ltm",
]

# Categories seen fewer than this many times in training are merged into one
# "infrequent" bucket (proto has 133 values, most with ~200 rows).
MIN_CATEGORY_COUNT = 1000

ATTACK_CATEGORIES = [
    "Normal", "Generic", "Exploits", "Fuzzers", "DoS", "Reconnaissance",
    "Analysis", "Backdoor", "Shellcode", "Worms",
]


def load_raw(path) -> pd.DataFrame:
    """Read an official UNSW-NB15 partition CSV (handles the BOM in the header)."""
    return pd.read_csv(Path(path), encoding="utf-8-sig")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """
    Fixed cleaning rules (no learning from data):
      1. tidy text columns (strip spaces, lowercase proto/service/state)
      2. service "-" means "no identified service" -> "none"
      3. normalise attack names (the full dataset spells "Backdoors" sometimes)
      4. clip 0/1 flag columns that contain stray values (e.g. is_ftp_login = 4)
      5. drop id + random TCP sequence-number columns
    Duplicates are NOT removed here: that is a training-set decision
    (see remove_duplicates) and the test set is kept exactly as published.
    """
    df = df.copy()
    for c in CATEGORICAL:
        df[c] = df[c].astype(str).str.strip().str.lower()
    df["service"] = df["service"].replace("-", "none")

    df["attack_cat"] = (
        df["attack_cat"].fillna("Normal").astype(str).str.strip()
        .replace({"Backdoors": "Backdoor", "": "Normal"})
    )
    unknown = set(df["attack_cat"]) - set(ATTACK_CATEGORIES)
    if unknown:
        raise ValueError(f"Unexpected attack categories: {sorted(unknown)}")

    for c in BINARY_FLAGS:
        df[c] = df[c].clip(upper=1)

    return df.drop(columns=[c for c in DROP_COLUMNS if c in df.columns])


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Drop exact duplicate rows (features + labels). Use on TRAINING data only."""
    return df.drop_duplicates().reset_index(drop=True)


def feature_columns(df: pd.DataFrame):
    """Return (numeric_columns, categorical_columns) used as model input."""
    feats = [c for c in df.columns if c not in TARGETS]
    return [c for c in feats if c not in CATEGORICAL], list(CATEGORICAL)


def split_xy(df: pd.DataFrame, target: str = "label"):
    """Split a cleaned DataFrame into X (features) and y ('label' or 'attack_cat')."""
    return df.drop(columns=TARGETS), df[target]


def build_preprocessor(df: pd.DataFrame) -> ColumnTransformer:
    """
    Encoding + scaling. FIT ON TRAINING DATA ONLY.
      categorical -> one-hot; rare + unseen categories go to an 'infrequent' column
      skewed nums -> log1p, then standardise (mean 0, std 1)
      other nums  -> standardise
    """
    numeric, categorical = feature_columns(df)
    skewed = [c for c in SKEWED if c in numeric]
    regular = [c for c in numeric if c not in skewed]

    skewed_pipe = Pipeline([
        ("log1p", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ])
    onehot = OneHotEncoder(
        handle_unknown="infrequent_if_exist",
        min_frequency=MIN_CATEGORY_COUNT,
        sparse_output=False,
    )
    return ColumnTransformer([
        ("cat", onehot, categorical),
        ("skewed", skewed_pipe, skewed),
        ("num", StandardScaler(), regular),
    ])
