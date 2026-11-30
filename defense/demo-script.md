# SentinelAI Defending a University Network

**Runtime target** 5–7 minutes for the live segment. Use Balanced mode and the Demo mode shortcuts. They start at 4× playback. The full slide deck hands off to the console before returning to limitations and conclusions.

## Assign presenters

- Presenter A covers motivation, SentinelAI and the research questions.
- Presenter B covers preprocessing, models and experimental design.
- Presenter C presents results and runs Scenes 1–4.
- Presenter D runs Scenes 5–6, takes the jury challenge and closes.

For three people, combine A and B. For two, pair A with B and C with D. Keep one keyboard operator. The other presenters should direct attention to the evidence.

## Preflight

Run `./launch.ps1` in PowerShell and open `http://127.0.0.1:8000/`. Choose Reset replay. Rehearse the default scenes once, then leave the Command Center open. Confirm an incident PDF downloads. The shortlist of demonstration records is deterministic. The generated incident IDs and timestamps change between runs.

## Live sequence

1. **0:00–0:40 · Normal operation.** Open Demo mode and choose **Normal operation**. “These are labeled benchmark flows assigned to simulated campus devices. Watch the analyzed-flow counter and the normal series grow. A normal dataset slice can still produce false alerts.” Open Network Map briefly while traffic is running.
2. **0:40–1:25 · Known attack.** Choose **Known attack**. “SentinelAI sends each flow through the trained Random Forest and Isolation Forest. The red outcome means the supervised score crossed the configured cutoff.” Wait for a recent incident, then open it.
3. **1:25–2:35 · Investigation.** Read the two scores and their thresholds. Point to one positive and one negative TreeSHAP term. “This explains the Random Forest score for this flow. We can check unusual measurements against normal reference values separately.” Open the assistant and ask **Why was this connection flagged?** Record the incident ID before switching scenarios.
4. **2:35–3:35 · Unfamiliar traffic.** Choose **Unfamiliar traffic**. Open an amber incident and compare both scores. “The model in this scene trained and chose thresholds without Fuzzers. This row comes from the examples flagged by Isolation Forest alone. Across all 5,801 Fuzzers records, recall moved from 46.97% to 48.16%. We saw 69 extra detections and 944 extra normal alerts.” If asked about a zero-day, describe the benchmark family exclusion protocol.
5. **3:35–4:30 · Rule versus hybrid.** Choose **Rule versus hybrid**. Scroll to **Replay comparison** and point to the counts as both detectors score the same records. “This sixty-flow sample illustrates the trade-off. The official test and strict test results are under AI Laboratory.” Show the 1% prevalence projection or the threshold slider if time permits.
6. **4:30–5:45 · Response and report.** Open an active incident from the current run. Click **Acknowledge**, then **Start investigation**. Select **Simulate quarantine**, confirm, and check the changed device on the Network Map. Return to the incident and download the PDF. “We can reconstruct the observed flow, the model scores and the actions we took in the simulation.”
7. **5:45–6:35 · Jury challenge.** Ask a jury member to select **Normal**, **Known**, or **Unfamiliar**. Wait for the model decision, then choose **Reveal ground truth**. Discuss the result even if the prediction disagrees with the label.

## Recovery and capture

- If the browser disconnects, confirm the PowerShell server still runs. Reload the localhost page. Use Reports & History to reopen an incident. A server restart creates a fresh live session but preserves saved incident records.
- If the explanation takes a few seconds, describe the score thresholds while it loads. The console caches the explanation after the first access.
- For backup recording, capture the full browser at 1280×720 or higher. Start with the Command Center, capture the known incident's SHAP panel, the unfamiliar incident's scores, the AI Laboratory Fuzzers row, and the simulated quarantine map. Finish by scrolling the downloaded PDF slowly enough to read its timestamp and timeline.
- For offline fallback, open the [backup captures and incident PDFs](backup/README.md). They were produced from a real run. Use the readout in this script to connect the screenshots to the experiment results.
