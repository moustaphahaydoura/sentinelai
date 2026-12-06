# SentinelAI — Intelligent Network Defense

**Detect. Explain. Investigate. Respond.**

SentinelAI is an offline network intrusion detection console for a simulated university network. It scores recorded UNSW-NB15 flows, explains model decisions, and lets analysts investigate and document incidents.

**Team** Alaa Mansour · Moustafa Haydoura · Wassim Fawaz · Asmaa Al Ali

**Supervisor** Dr. Mohammad Kobaissi

## Run the demo

Use Python 3.12, Node.js and PowerShell. From the repository root:

```powershell
.\launch.ps1 -Setup  # first run installs dependencies and builds the frontend
.\launch.ps1         # subsequent runs work offline
```

Open [SentinelAI on localhost](http://127.0.0.1:8000/) and select **Demo mode**. The saved model release and replay rows load at startup. The demo uses synthetic device assignments and replay timestamps. Quarantine changes the simulation and the incident timeline.

On macOS or Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-runtime.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Results

- On the official test set, the reference Random Forest had a **26.84% false-positive rate** and **98.67% recall**. The TTL rule had a **51.83% false-positive rate** and **99.81% recall**.
- There were **8,542** test flows with feature-identical records in the official training partition. After exclusion, the stricter test contains **73,790** flows. The v1 hybrid reached **9.47% FPR** and **91.26% recall** in Low false alarms mode on this subset.
- In the held-out Fuzzers fold, anomaly detection added **69 detections** and **944 false alerts** over the supervised detector. Demo mode includes an explicitly selected example of that disagreement.

## Reproduce

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv\Scripts\python.exe download_data.py
.venv\Scripts\python.exe -m src.sentinel_experiments
.venv\Scripts\python.exe -m src.sentinel_calibration
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m src.sentinel_benchmark
```

For training, place the official CSVs in `data/raw/` with the downloader. If the mirror is unavailable, retrieve the train and test partitions from UNSW Canberra and verify the checksums. Follow the dataset's academic-use terms. Stop the console before regenerating model artifacts. [UNSW Canberra dataset and terms](https://research.unsw.edu.au/projects/unsw-nb15-dataset)

## NetFlow v3 research

The NetFlow v3 pilot trains on chronological NF-UNSW-NB15-v3 flows and evaluates CIC2018 and ToN-IoT as separate network domains. It compares UNSW-only training with training on UNSW plus BoT-IoT, including a held-out attack family and an unlabeled adaptation experiment. [Dataset strategy and reproduction](docs/netflow-v3.md) · [Pilot evidence](reports/netflow-v3/pilot.json)

## Uncertainty-aware IDS research

Open the **Evaluation lab** to compare calibrated models, inspect the nine held-out-family experiments and replay selected triage cases with TreeSHAP. The research pipeline audits historical false positives and measures how review, detector fusion and network shift affect alerts. [Methods and reproduction](docs/robust-ids.md) · [Literature review](docs/ids-literature.md) · [Experimental results](reports/robust-ids/)

## Project structure

- The research notebooks cover data exploration, model training, benchmark evaluation, and held-out-family experiments. [Notebooks](notebooks/) · [Evaluation reports](reports/)
- [SentinelAI notebook](notebooks/04_sentinelai_evaluation.ipynb), [training code](src/sentinel_experiments.py), [model release](models/sentinel-v1/) and [results](reports/sentinel-v1/) expose the experiments and deployment artifacts.
- [Backend](app/main.py), [frontend](frontend/src/) and [tests](tests/) implement and verify the five console pages, replay, investigations and local exports.
- [Defense pack](defense/) includes the report, architecture and data flow diagrams, PowerPoint, study guide, jury questions, cheat sheet, demo script, screenshots and sample incident PDFs.

This is a single-process, loopback-only research demonstrator. Reset starts a new replay run and retains prior incidents in SQLite. Use the packaged model files from the project release.
