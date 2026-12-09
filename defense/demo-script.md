# SentinelAI Defending a University Network

## Optional experimental walkthrough

Keep the original V1 demonstration as the default. To show the controlled
experimental extension, stop replay, select **Optimized RF31 · experimental**,
keep **Low false alarms**, and explicitly enable **RF score review** and
**Service IF investigation**. Select **Experimental queue walkthrough** and start.
Its six chosen development/calibration flows illustrate two immediate RF alerts,
two review cases and two anomaly cases. They include wrong decisions and must
not be presented as an accuracy evaluation or independent validation.

Open an anomaly case: point out that its rank is unusualness evidence and its
RF score remains below the immediate-alert cutoff. SHAP explains the recorded
RF, not IF or causality. Notes, simulated quarantine/release and exports work
as before. Compare both engines on the identical replay flows in Command Center
or AI Laboratory. The new Laboratory metrics are grouped development results;
the preserved historical panels below apply to V1. Budget exploration does not
retune replay. The V1 held-out-Fuzzers example is not an unseen-family experiment
for RF31, which was trained with all families.

Use **Return to V1** when stopped, or **Reset replay**, to restore the original
engine. The existing slide deck and original sequence below retain their V1
research scope; no independent validation or live protection should be claimed.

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
6. **4:30–5:45 · Response and report.** Open an active incident from the current run. Click **Acknowledge**, then **Start investigation**. Save a short **Analyst note** describing the evidence. Select **Simulate quarantine**, confirm, and check the changed device on the Network Map. Return to Threat Investigation, use **Release simulated quarantine**, confirm, then **Resolve incident** and download the PDF. “We can reconstruct the flow evidence and our actions. The marker never blocks packets, and replay scoring continues.”
7. **5:45–6:35 · Jury challenge.** Ask a jury member to select **Normal**, **Known**, or **Unfamiliar**. Wait for the model decision, then choose **Reveal ground truth**. Discuss the result even if the prediction disagrees with the label.

## Recovery and capture

- If the browser disconnects, confirm the PowerShell server still runs. Reload the localhost page. Use Reports & History to reopen an incident. A server restart creates a fresh live session but preserves saved incident records.
- If the explanation takes a few seconds, describe the score thresholds while it loads. The console caches the explanation after the first access.
- For backup recording, capture the full browser at 1280×720 or higher. Start with the Command Center, capture the known incident's SHAP panel, the unfamiliar incident's scores, the AI Laboratory Fuzzers row, and the simulated quarantine map. Finish by scrolling the downloaded PDF slowly enough to read its timestamp and timeline.
- For offline fallback, open the [backup captures and incident PDFs](backup/README.md). They were produced from a real run. Use the readout in this script to connect the screenshots to the experiment results.

## Updated interface talking points

- **Detection priority** is a documented analyst policy: Critical means both alert
  thresholds crossed, High means supervised-only, Medium means anomaly-only and
  Low means review-band. It is not a learned estimate of business impact or proof
  of compromise. Open the incident for the policy reason.
- The **Attack timeline** shows replay-time events. Device priority falls when
  incidents resolve; observed flow totals remain historical counts for this run.
- In **Reports & History**, select Current replay only, a device and a priority.
  Search an exact `SA-` ID and show that the filtered CSV uses the same criteria.
- Explain the **SHAP equation** as baseline plus all feature effects, with rounded
  values. The visible list contains only the strongest contributions. SHAP explains
  the Random Forest score; normal reference intervals describe anomaly evidence.
- **Model card & calibration** uses the saved calibration experiment. Brier loss
  worsened on both partitions, so calibration remains undeployed. Scores must not
  be described as real-world attack probabilities.
- The existing PowerPoint/cheat sheet retain their research claims and shorter
  workflow. Use these notes for the additional controls. The backup screenshots
  and sample incident PDFs have been refreshed from the improved application.
