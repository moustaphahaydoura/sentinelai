"""Export a compact research comparison and reproducible static figure."""
import argparse
import csv
import json
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter
import numpy as np


NAMES = {
    "rf": "RF", "rf_cost": "Cost RF", "rf_without_ttl": "RF without TTL", "extra_trees": "Extra Trees",
    "xgb_standard": "XGBoost", "xgb_benign_cost": "Cost XGBoost",
    "lgbm_standard": "LightGBM", "lgbm_benign_cost": "Cost LightGBM",
}


def export(report, directory):
    scopes = report["scopes"]
    closed = scopes["closed"]
    budget = f"fpr_{report['config']['sensitivity_budget']:g}"
    grouped = []
    for name, scope in scopes.items():
        policy = "recall_0.95" if name == "closed" else budget
        for detector, metrics in {**scope["supervised"], **scope["strategies"]}.items():
            for partition in ("official", "strict"):
                point = metrics["operating_points"][policy][partition]
                grouped.append({"scope": name, "policy": policy, "partition": partition, "detector": detector,
                                **{key: point.get(key) for key in ("n", "fpr", "recall", "unknown_recall",
                                                                "unknown_support", "known_recall", "precision")}})
    with (directory / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(grouped[0]))
        writer.writeheader()
        writer.writerows(grouped)

    fig = Figure(figsize=(12, 8), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 2)
    ax, reliability, families, review = axes.ravel()
    colors = ["#245478", "#147e76", "#c25a34"]
    names = list(closed["supervised"])
    subset = {row["detector"]: row for row in grouped
              if row["scope"] == "closed" and row["partition"] == "strict"}
    positions = np.arange(len(names))
    for column, color, width in (("fpr", colors[0], -.17), ("recall", colors[1], .17)):
        ax.barh(positions + width, [subset[name][column] for name in names], height=.30, color=color,
                label="Recall" if column == "recall" else "False-alert rate")
    ax.set_yticks(positions, [NAMES.get(name, name) for name in names])
    ax.invert_yaxis()
    ax.set_title("Feature-disjoint test at 95% validation recall target")
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.08), ncols=2, frameon=False)
    chosen = closed["supervised"][closed["supervised_selection"]]
    reliability.plot([0, 1], [0, 1], "--", color="#999999")
    for index, (method, result) in enumerate(chosen["reliability"].items()):
        bins = result["test"]["bins"]
        reliability.plot([row["mean"] for row in bins], [row["observed"] for row in bins], "o-",
                         ms=3, color=colors[index], label=f"{method} ({result['test']['brier']:.3f})")
    reliability.set(title="Official-test calibration (Brier score)", xlabel="Mean attack probability",
                    ylabel="Observed attack fraction", xlim=(0, 1), ylim=(0, 1))
    reliability.legend()
    held = [name for name in scopes if name != "closed"]
    positions = np.arange(len(held))
    for detector, legend, color, offset in (("rf", "Supervised RF", colors[0], -.16), ("or", "OR hybrid", colors[1], .16)):
        rows = {row["scope"]: row["unknown_recall"] for row in grouped if row["partition"] == "strict"
                and row["scope"] in held and row["detector"] == detector}
        families.bar(positions + offset, [rows[name] if rows[name] is not None else np.nan for name in held],
                     width=.30, color=color, label=legend)
    families.set_xticks(positions, held, rotation=33, ha="right")
    families.set_title("Excluded-family recall at matched validation budget")
    families.yaxis.set_major_formatter(PercentFormatter(1))
    families.set_ylim(0, 1.18)
    families.set_yticks(np.linspace(0, 1, 6))
    families.legend(loc="upper center", ncols=2, frameon=False)
    steps = list(closed["selective_at_budget"].values())
    review.plot([row["strict"]["coverage"] for row in steps], [row["strict"]["selective_risk"] for row in steps],
                "o-", color=colors[2])
    review.set(title="Selective risk on automated decisions", xlabel="Coverage", ylabel="Conditional error rate")
    review.xaxis.set_major_formatter(PercentFormatter(1))
    review.yaxis.set_major_formatter(PercentFormatter(1))
    for panel in axes.ravel():
        panel.grid(alpha=.18)
        panel.set_axisbelow(True)
    fig.savefig(directory / "comparison.png", dpi=145, metadata={"Title": "SentinelAI experimental comparison"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("reports/robust-ids/pilot.json"))
    args = parser.parse_args()
    export(json.loads(args.report.read_bytes()), args.report.parent)


if __name__ == "__main__":
    main()
