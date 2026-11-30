"""Measure warmed inference and decision-to-storage throughput on bundled replay rows."""
import json
from pathlib import Path
import platform
import tempfile
from time import perf_counter

import numpy as np

from app.main import Replay
from app.store import Store
from src.sentinel import Engine, RELEASE, RESULTS


def main():
    scenarios = json.loads((RELEASE / "replay.json").read_text(encoding="utf-8"))
    scenario = scenarios["mixed"]
    engine = Engine()
    engine.predict(scenario["rows"][0], "balanced", "full")
    engine.explain(scenario["rows"][0], "full")
    inference, processing, explanations = [], [], []
    with tempfile.TemporaryDirectory() as scratch:
        replay = Replay(Store(Path(scratch) / "bench.sqlite3"), engine, scenarios)
        for row in scenario["rows"]:
            start = perf_counter()
            result = engine.predict(row, "balanced", "full")
            replay.accept(row, scenario, result)
            replay.index += 1
            inference.append(result["latency_ms"])
            processing.append((perf_counter() - start) * 1000)
            if result["decision"] != "normal":
                start = perf_counter()
                engine.explain(row, "full")
                explanations.append((perf_counter() - start) * 1000)
    data = {
        "flows": len(inference), "incidents": len(explanations), "platform": platform.platform(),
        "processor": platform.processor(), "python": platform.python_version(),
        "inference_ms_p50": float(np.percentile(inference, 50)),
        "inference_ms_p95": float(np.percentile(inference, 95)),
        "processing_ms_p50": float(np.percentile(processing, 50)),
        "processing_ms_p95": float(np.percentile(processing, 95)),
        "processing_flows_per_second": len(processing) * 1000 / sum(processing),
        "uncached_explanation_ms_p50": float(np.percentile(explanations, 50)) if explanations else None,
        "scope": "Single process. Processing includes feature transforms, both models, rule and SQLite writes. Uncached TreeSHAP is timed separately. Excludes pacing, HTTP and rendering.",
    }
    (RESULTS / "benchmark.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
