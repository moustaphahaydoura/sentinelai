"""
evaluate.py — shared metrics + chart style, used by notebooks 02/03 and the demo.
"""
import time
from pathlib import Path

import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

# ---------- metrics ----------
def scores(y_true, y_pred) -> dict:
    """Binary metrics with Attack (1) as the positive class."""
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
    }


def fit_and_score(model, X_train, y_train, X_eval, y_eval) -> dict:
    """Train a model, predict on the evaluation set, return metrics + timings."""
    t = time.perf_counter(); model.fit(X_train, y_train); fit_s = time.perf_counter() - t
    t = time.perf_counter(); pred = model.predict(X_eval); pred_s = time.perf_counter() - t
    return {**scores(y_eval, pred), "train_sec": fit_s, "predict_sec": pred_s}


def rule_baseline(df):
    """The rule from notebook 01: flag as Attack if sttl is 62 or 254."""
    return df["sttl"].isin([62, 254]).astype(int)


# ---------- one chart style for the whole report ----------
COLORS = {"blue": "#2a78d6", "orange": "#eb6834", "aqua": "#1baf7a", "yellow": "#eda100",
          "ink": "#0b0b0b", "ink2": "#52514e", "muted": "#898781",
          "grid": "#e1e0d9", "axis": "#c3c2b7", "surface": "#fcfcfb"}


def set_style():
    c = COLORS
    plt.rcParams.update({
        "figure.facecolor": c["surface"], "axes.facecolor": c["surface"], "savefig.facecolor": c["surface"],
        "axes.edgecolor": c["axis"], "axes.labelcolor": c["ink2"], "text.color": c["ink"],
        "xtick.color": c["muted"], "ytick.color": c["muted"], "axes.grid": True, "grid.color": c["grid"],
        "grid.linewidth": 0.6, "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
        "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "legend.frameon": False, "figure.dpi": 110,
    })


def save_fig(fig, folder, name):
    fig.tight_layout()
    fig.savefig(Path(folder) / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.show()
