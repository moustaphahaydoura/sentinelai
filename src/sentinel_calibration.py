"""Fit a validation-only calibration reference and audit transport to the test partitions."""
import json

import joblib
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss

from src.preprocess import remove_duplicates
from src.sentinel import RELEASE, RESULTS
from src.sentinel_experiments import feature_keys, features, load_partition, partition


def main():
    official_train, official_test = load_partition("training"), load_partition("testing")
    _, validation = partition(remove_duplicates(official_train))
    strict = official_test.loc[~feature_keys(official_test).isin(feature_keys(official_train))]
    bundle = joblib.load(RELEASE / "full.joblib")
    pre, model = bundle["pre"], bundle["model"]

    def predict(frame):
        return model.predict_proba(pre.transform(features(frame)))[:, 1]

    calibrator = IsotonicRegression(out_of_bounds="clip")
    calibrator.fit(predict(validation), validation.label)
    evidence = {"method": "Isotonic regression fitted on grouped validation only",
                "validation_rows": len(validation), "deployed": False,
                "scope": "Calibration sensitivity analysis. Test labels are used only to compute Brier losses."}
    for name, frame in (("official", official_test), ("strict", strict)):
        raw = predict(frame)
        evidence[name] = {"rows": len(frame), "raw_brier": float(brier_score_loss(frame.label, raw)),
                          "isotonic_brier": float(brier_score_loss(frame.label, calibrator.predict(raw)))}
    (RESULTS / "calibration.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
