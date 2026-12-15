# SentinelAI

SentinelAI is an offline network intrusion detection console for a simulated university network. It replays recorded UNSW-NB15 flows, explains model decisions with SHAP, and lets analysts investigate and document incidents.

**Team** · Alaa Mansour, Moustafa Haydoura, Wassim Fawaz, Asmaa Al Ali  
**Supervisor** · Dr. Mohammad Kobaissi

## Run the demo

On Windows, install 64-bit Python 3.12 and Node.js 22.18 or newer. From the repository root in PowerShell:

```powershell
.\launch.ps1 -Setup
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and select **Demo mode**. Setup installs dependencies and builds the frontend. After setup, run `.\launch.ps1` to start the demo offline. The checkout includes the model and replay files.

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for macOS/Linux setup, offline installation, and verification commands.

## Explore the console

- **Replay:** V1 is the default detector. Stop replay before selecting **Optimized RF31 · experimental** or changing its optional review and service anomaly queues.
- **Incidents:** Inspect SHAP explanations, add analyst notes, simulate quarantine, and export incident records as CSV or PDF. Replay resets preserve incident history in local SQLite storage.
- **AI Laboratory:** Explore the saved RF31 grouped development comparison and the uncertainty study. The V1 test results and RF31 development results use different evaluation protocols.

## Evaluation and project files

The reference Random Forest achieved **98.67% attack recall** and a **26.84% false-positive rate** on the official UNSW-NB15 test set. On the feature-disjoint test subset, the V1 hybrid in **Low false alarms** mode achieved **91.26% recall** and a **9.47% false-positive rate**.

- [Backend](app/) · [Frontend](frontend/) · [Tests](tests/)
- [Notebooks](notebooks/) · [Evaluation reports](reports/) · [Defense materials](defense/)
- [Uncertainty-aware IDS study](docs/robust-ids.md) · [NetFlow v3 pilot](docs/netflow-v3.md) · [Verification results](submission/final-fixes-verification.json)
