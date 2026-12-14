// Requires @oai/artifact-tool via SENTINEL_ARTIFACT_MODULES. Run from any working directory.
import fs from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const root = path.dirname(here)
const read = async name => JSON.parse(await fs.readFile(path.join(root, 'reports', 'sentinel-v1', name), 'utf8'))
const data = await read('evaluation.json')
const benchmark = await read('benchmark.json')
const artifactRoot = process.env.SENTINEL_ARTIFACT_MODULES
if (!artifactRoot) throw new Error('Set SENTINEL_ARTIFACT_MODULES to the bundled node_modules directory.')
const { Presentation, PresentationFile } = await import(pathToFileURL(path.join(artifactRoot, '@oai/artifact-tool/dist/artifact_tool.mjs')).href)
const staging = path.join(root, '.qa', 'deck')
await fs.mkdir(staging, {recursive: true})
const deck = Presentation.create({slideSize: {width: 1280, height: 720}})

const ink = '#EDF5FF', muted = '#ABC0D9', teal = '#59E2D1', red = '#FF879C', amber = '#F9C97B'
const navy = '#0C1829', block = '#162940', rule = '#334A64'
const pct = n => (100 * n).toFixed(2) + '%'
const quote = (s, text, sources = []) => { s.speakerNotes.text = [text, ...sources.map(x => 'Source: ' + x)].join('\n\n') }
const paper = {
  data: 'https://research.unsw.edu.au/projects/unsw-nb15-dataset',
  rf: 'https://doi.org/10.1023/A:1010933404324',
  xgb: 'https://doi.org/10.1145/2939672.2939785',
  anomaly: 'https://doi.org/10.1109/ICDM.2008.17',
  shap: 'https://arxiv.org/abs/1802.03888',
  eval: 'reports/sentinel-v1/evaluation.json',
  runtime: 'reports/sentinel-v1/benchmark.json',
}

function shape(s, x, y, w, h, fill, geometry = 'rect') {
  return s.shapes.add({geometry, position:{left:x, top:y, width:w, height:h}, fill, line:{fill:'none',width:0}})
}
function text(s, value, x, y, w, h, size, color = ink, bold = false) {
  const box = shape(s, x, y, w, h, 'none', 'textbox')
  box.text = value
  box.text.style = {fontFamily:'Arial', fontSize:size, color, bold, verticalAlignment:'middle', insets:0}
  return box
}
function slide(title) {
  const s = deck.slides.add()
  s.background.fill = navy
  shape(s, 70, 67, 38, 4, teal)
  text(s, title, 70, 85, 1140, 82, 49, ink, true)
  shape(s, 70, 647, 1140, 1, rule)
  text(s, 'SentinelAI  /  Computer Science FYP', 70, 656, 800, 30, 16, muted)
  return s
}
function list(s, items) {
  for (const [i, item] of items.entries()) {
    const y = 200 + i * 101
    shape(s, 70, y + 3, 5, 57, item.color ?? teal)
    text(s, item.title, 91, y, 1080, 36, 29, ink, true)
    text(s, item.detail, 91, y + 42, 1080, 34, 22, muted)
  }
}
function steps(s, data) {
  const width = (1140 - (data.length - 1) * 34) / data.length
  data.forEach(([title, detail], index) => {
    const x = 70 + index * (width + 34)
    shape(s, x, 249, width, 145, block, 'roundRect')
    text(s, title, x + 17, 263, width - 34, 52, 26, teal, true)
    text(s, detail, x + 17, 320, width - 34, 53, 20, muted)
    if (index < data.length - 1) text(s, '→', x + width + 4, 301, 30, 32, 25, muted)
  })
}
function bars(s, rows, unit, max) {
  rows.forEach(([label, value, color], i) => {
    const y = 198 + i * 68
    text(s, label, 72, y, 250, 40, 22, ink, true)
    shape(s, 336, y + 11, 651, 20, block)
    shape(s, 336, y + 11, Math.max(2, value / max * 651), 20, color)
    text(s, unit(value), 1005, y, 200, 40, 24, color, true)
  })
}
function stats(s, entries) {
  entries.forEach(([primary, secondary, color], i) => {
    const width = 1120 / entries.length
    const x = 70 + i * width
    text(s, primary, x, 250, width - 15, 90, 58, color, true)
    text(s, secondary, x, 346, width - 27, 65, 23, muted)
  })
}

const cover = deck.slides.add()
cover.background.fill = navy
shape(cover, 72, 126, 60, 5, teal)
text(cover, 'SentinelAI', 70, 150, 1100, 123, 105, ink, true)
text(cover, 'Intelligent Network Defense', 75, 288, 1090, 67, 47, teal, true)
text(cover, 'Detect. Explain. Investigate. Respond.', 76, 373, 1100, 43, 27, muted)
text(cover, 'Alaa Mansour · Moustafa Haydoura · Wassim Fawaz · Asmaa Al Ali', 76, 563, 1130, 39, 23, ink)
text(cover, 'Final-year Computer Science project  /  Supervisor Dr. Mohammad Kobaissi', 76, 609, 1120, 32, 19, muted)
quote(cover, 'Presenter A. Good afternoon. SentinelAI detects suspicious network traffic, shows which measurements influenced its decisions, and lets an analyst record a response. We tested when machine learning reduces false alarms and what anomaly detection adds.')

let s = slide('What would you investigate first?')
const old = data.original.test
stats(s, [[old.rule.fp.toLocaleString(), 'Normal flows flagged by the TTL rule', red],
          [old.rule.fn.toLocaleString(), 'Attacks missed by the same rule', amber]])
text(s, 'Both counts come from the official 82,332-flow test.', 71, 502, 1100, 52, 31, ink, true)
quote(s, 'Presenter A. Our rule caught almost every attack in this benchmark. It also flagged more than 19,000 normal flows. Ask the jury what an analyst would do with that volume. Use this example to introduce the queue and the trade-off between misses and false alarms.', [paper.eval])

s = slide('Three research questions')
list(s, [
  {title:'Detect', detail:'Can supervised learning reduce false alarms against the TTL rule?'},
  {title:'Find unfamiliar behavior', detail:'Does the anomaly detector recover any missed held-out attacks?'},
  {title:'Explain', detail:'Which measured features moved a particular attack score?'},
])
quote(s, 'Presenter A. We can evaluate the first two questions quantitatively. For the third, we demonstrate evidence that an analyst can inspect and test its mathematical consistency. Analyst workload and decision quality need a separate user study.')

s = slide('From benchmark traffic to incident evidence')
list(s, [
  {title:'Data and baselines', detail:'UNSW-NB15, shared preprocessing, a TTL rule and classical classifiers'},
  {title:'Evaluation', detail:'Feature-disjoint validation and held-out-family tests'},
  {title:'Investigation', detail:'Isolation Forest, TreeSHAP, incident replay and simulated response'},
])
quote(s, 'Presenter A. We use UNSW-NB15 for all comparisons. The notebooks cover exploratory analysis, the TTL reference, supervised training and evaluation. The console brings the scores and explanations together for a simulated investigation. Presenter B will explain how we split and preprocess the data.', [paper.data, 'defense/architecture.md'])

s = slide('Preprocessing groups identical inputs')
steps(s, [['Clean', 'Normalize, drop ID and sequence numbers'], ['Group', 'Keep identical cleaned inputs together'],
          ['Fit', 'Encode and scale on the fitting partition'], ['Evaluate', 'Official and feature-disjoint test']])
text(s, 'A random split left 1,617 validation rows overlapping training.', 72, 477, 1130, 55, 30, amber, true)
quote(s, 'Presenter B. Deduplicating with labels included can leave identical inputs with different outcomes on opposite sides of a random split. We group by cleaned inputs before splitting. The training partition determines the encoder and scaler settings.', [paper.eval])

s = slide('A flow moves through two detectors')
steps(s, [['Replay', 'Versioned benchmark flow records'], ['FastAPI', 'Validation, model inference and replay state'],
          ['React', 'Chart, map and incident workflow'], ['SQLite', 'Evidence, status and incident timeline']])
text(s, 'WebSocket updates drive the on-screen replay.', 72, 480, 1120, 43, 27, muted)
quote(s, 'Presenter B. The server scores recorded flow features and sends state updates over a WebSocket. The browser runs the interface and control requests. SQLite retains incidents and timeline actions. Synthetic devices only affect the display and history.', ['defense/architecture.md'])

s = slide('Random Forest combines tree predictions')
steps(s, [['Tree samples', 'Fit trees on sampled flows'], ['Leaf estimates', 'Each tree estimates the attack class'],
          ['Average', 'Combine 200 estimates into one score']])
text(s, 'The forest uses 200 trees with a maximum depth of 20.', 72, 476, 1130, 50, 29, teal, true)
quote(s, 'Presenter B. A split asks a question about a feature, such as whether a measurement crosses a value. Each tree routes the row to a leaf and returns its estimated probability from that leaf. Average those estimates. Treat the result as a score until it is calibrated on representative traffic.', [paper.rf])

s = slide('Isolation Forest looks for unusual flows')
steps(s, [['Learn normal', 'Fit only on normal training flows'], ['Split randomly', 'An unusual point often isolates sooner'],
          ['Score novelty', 'Higher values mean more unusual']])
text(s, 'An anomaly is a reason to investigate.', 72, 474, 1110, 52, 31, amber, true)
quote(s, 'Presenter B. Isolation Forest makes random partitions instead of learning an attack label at each split. Points isolated in fewer splits tend to score as more unusual. A new legitimate service can also look unusual. That is why the app preserves the novelty score and marks the outcome for investigation.', [paper.anomaly])

s = slide('Two cutoffs drive the hybrid decision')
steps(s, [['Attack cutoff', 'Crossed → suspected attack'], ['Novelty cutoff', 'Crossed alone → anomaly'],
          ['Review band', 'Near attack cutoff → review'], ['Below cutoffs', 'Show as normal']])
text(s, 'Balanced full profile  /  Attack 0.500  /  Anomaly 0.618', 72, 479, 1130, 50, 30, teal, true)
quote(s, 'Presenter B. We check the supervised threshold first, then novelty, then review. Binary benchmark metrics count the first two as positive. Review cases still appear in the console. The modes use validation-selected supervised cutoffs and percentiles of normal validation scores.', [paper.eval])

s = slide('TreeSHAP explains the supervised score')
list(s, [
  {title:'Baseline plus signed contributions', detail:'Positive features raise the score. Negative features lower it.'},
  {title:'Global view', detail:'Mean absolute feature influence over 160 grouped validation flows'},
  {title:'Independent anomaly evidence', detail:'Compare measurements with normal training reference intervals', color:amber},
])
quote(s, 'Presenter B. Describe a model explanation as a score breakdown. Group the one-hot values back to their original feature. For anomaly alerts we compare the observed values with the central range of normal traffic. The comparison supplies context and is separate from the Isolation Forest computation.', [paper.shap, paper.eval])

s = slide('We froze the model before testing')
stats(s, [[data.data.grouped_train.toLocaleString(), 'Rows used for fitting', teal],
          [data.data.grouped_validation.toLocaleString(), 'Grouped validation rows', ink],
          [data.data.strict_test.toLocaleString(), 'Feature-disjoint test rows', amber]])
text(s, 'Official test retained for comparison  /  82,332 flows', 71, 502, 1130, 52, 30, ink, true)
quote(s, 'Presenter B. Explain that the test set did not choose thresholds. The stricter subset removes 8,542 records with exact cleaned-feature matches anywhere in the official training partition. It retains 73,790. Feature equality does not guarantee that capture sessions or histories are independent. Hand over to Presenter C.', [paper.eval])

s = slide('Random Forest led grouped-validation F1')
bars(s, Object.entries(data.model_comparison).map(([name, row]) => [name, row.f1, name === 'Random Forest' ? teal : '#8AABC6']), n => n.toFixed(4), 1)
quote(s, 'Presenter C. At the common cutoff, both ensemble models reached about 0.94 F1. XGBoost had a slightly lower false-positive rate and scored the batch faster. We selected Random Forest because it achieved the highest measured F1 among the model configurations we tested.', [paper.eval, paper.xgb])

s = slide('For fewer false alarms, recall falls')
const low = data.official.modes.low.hybrid
bars(s, [['TTL rule',old.rule.fpr,red], ['Reference Random Forest',old.forest.fpr,teal],
         ['v1 hybrid · Balanced',data.official.modes.balanced.hybrid.fpr,amber], ['v1 hybrid · Low',low.fpr,teal]], pct, .6)
text(s, 'Official test false-positive rates  /  v1 Low recall ' + pct(low.recall), 72, 502, 1130, 52, 25, muted)
quote(s, 'Presenter C. The reference Random Forest produced fewer false alarms than the TTL rule at a modest recall cost. Low mode cuts official FPR to 9.44% and misses more attacks. Balanced FPR rose from 10.88% on validation to 31.03% on the official test.', [paper.eval])

s = slide('Anomaly detection added 69 Fuzzers alerts')
const f = data.held_out.find(row => row.family === 'Fuzzers')
stats(s, [[pct(f.supervised.recall), 'Supervised recall', ink], [pct(f.hybrid.recall), 'Hybrid recall', teal],
          ['+'+f.extra_false_alarms.toLocaleString(), 'Extra alerts on normal flows', amber]])
text(s, '5,801 withheld Fuzzers test records  /  35,527 normal records', 71, 501, 1120, 52, 28, muted)
quote(s, 'Presenter C. The model for this fold trained and chose thresholds without Fuzzers or identical feature peers. Hybrid recall increased by only 1.19 percentage points, and its FPR rose from 7.05% to 9.71%. Backdoor also gained detections. Analysis and Reconnaissance did not. The live example is selected to show the disagreement, not used as performance evidence.', [paper.eval])

s = slide('A local analyst workflow')
steps(s, [['Monitor', 'Replay and observe flow decisions'], ['Investigate', 'Open scores and evidence'],
          ['Respond', 'Record a simulated quarantine'], ['Report', 'Download the incident timeline']])
text(s, `Measured median detection ${benchmark.inference_ms_p50.toFixed(0)} ms per flow on the test laptop.`, 71, 482, 1140, 50, 27, teal, true)
quote(s, 'Presenter C. The build runs locally after setup and loads saved artifacts. The reported detector median measures feature transforms, both models and the rule. Opening an incident calculates TreeSHAP on demand. The response workflow stores a simulation marker and audit actions.', [paper.runtime])

s = slide('Defending a university network')
list(s, [
  {title:'Start the campus replay', detail:'Normal traffic → known attack → open the local explanation'},
  {title:'Run the family-excluded model', detail:'Investigate the unfamiliar flow and compare with the TTL rule'},
  {title:'Record the simulated response', detail:'Acknowledge, quarantine, export and invite a jury challenge'},
])
quote(s, 'Presenter C and D. Switch to the Command Center now and follow defense/demo-script.md. Give the audience a few seconds to read each pair of scores. Use the Results and Limitations slide to resume after the demo. If local inference pauses, show the saved incident report and explain which benchmark row produced it.')

s = slide('The results have defined limits')
list(s, [
  {title:'Benchmark transfer', detail:'Lab traffic, TTL artifacts and shared capture context'},
  {title:'Alarm workload', detail:'Projected precision drops sharply when attacks are rare', color:amber},
  {title:'Evidence scope', detail:'Simulated devices, held-out benchmark families and no analyst user study'},
])
quote(s, 'Presenter D. Return from the demo. We cannot infer how the same model would behave on a campus link. A fixed-rate prevalence projection illustrates the risk of too many false alerts. Held-out families describe a controlled experiment. Our explanations are technically verifiable, and we have not measured gains in analyst productivity.', [paper.eval])

s = slide('What we would validate next')
list(s, [
  {title:'Collect authorized network evidence', detail:'Use a feature-compatible extractor or retrain with compatible records'},
  {title:'Test across time and sites', detail:'Measure local FPR, recall, calibration and alert workload'},
  {title:'Study the investigation workflow', detail:'Compare analyst accuracy and time with and without explanations'},
])
quote(s, 'Presenter D. Start with a matched data pipeline. Generic Zeek connection logs omit several benchmark-specific features. A compatible extraction and fresh evaluation come before connecting to a real network. With appropriate data and approved conditions, test whether explanations improve analyst decisions.')

s = slide('Detection results and incident evidence')
text(s, 'Fewer false alarms against the TTL rule', 73, 208, 1130, 58, 38, teal, true)
text(s, 'A measurable gain on two held-out families', 73, 305, 1130, 58, 38, ink, true)
text(s, 'Per-flow evidence and an offline response workflow', 73, 401, 1130, 58, 37, ink, true)
quote(s, 'Presenter D. Random Forest is the primary detector. The anomaly model added detections and false alerts, both of which the jury can inspect. The console makes the measurements, explanations and incident actions available in one place. Thank the jury and open the floor.')

const candidate = path.join(staging, 'SentinelAI-FYP-Defense.draft.pptx')
await (await PresentationFile.exportPptx(deck)).save(candidate)
if (process.env.SENTINEL_PRESENTATION_SKILL && process.env.SENTINEL_RUNTIME_PYTHON) {
  const skill = process.env.SENTINEL_PRESENTATION_SKILL
  const {finalizePresentation} = await import(pathToFileURL(path.join(skill,'container_tools','artifact_tool_utils.mjs')).href)
  const receipt = await finalizePresentation({
    workspaceDir: root, candidatePath: candidate, finalPath: path.join(here, 'SentinelAI-FYP-Defense.pptx'),
    pythonExecutable: process.env.SENTINEL_RUNTIME_PYTHON,
    integrityValidatorPath: path.join(skill,'container_tools','inspect_presentation_package_integrity.py'),
    layoutValidatorPath: path.join(skill,'container_tools','inspect_presentation_layout_geometry.py'),
    layoutArgs: ['--expected-slide-size-emu','12192000,6858000'],
    explicitTotalSlideCount: 19, fontPolicy: {basis:'design',families:['Arial']},
    verifyArtifactToolImport: true, receiptPath: path.join(staging, 'validation.json'),
  })
  console.log(JSON.stringify(receipt))
} else {
  console.log(candidate)
}
if (process.env.SENTINEL_RENDER_DECK === '1') {
  for (let i = 0; i < deck.slides.items.length; i++) {
    const png = await deck.render({slide:i})
    await fs.writeFile(path.join(staging, `slide-${String(i + 1).padStart(2,'0')}.png`), new Uint8Array(await png.arrayBuffer()))
  }
}
