import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity, ArrowDownToLine, ArrowRight, AudioWaveform, Bell, ChartNoAxesCombined, ChevronDown, CircleAlert, CircleHelp,
  ClipboardList, Cpu, FileText, FlaskConical, Gauge, History, LayoutGrid, LockKeyhole, Maximize2,
  Menu, Network, Pause, Play, Radio, RotateCcw, Search, Send, Shield, ShieldAlert, Sparkles, Square, X,
} from 'lucide-react'
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import '@xyflow/react/dist/style.css'
import './styles.css'
import {
  api, clock, deviceNames, format, incidentId, labels, modes, percent,
  type Device, type Decision, type Evaluation, type Incident, type Metrics,
  type Mode, type Page, type Recent, type ReplayCommand, type Scenario, type State, type Status,
} from './data'

const navigation = [
  { id: 'command', label: 'Command Center', icon: LayoutGrid },
  { id: 'map', label: 'Network Map', icon: Network },
  { id: 'investigate', label: 'Threat Investigation', icon: ShieldAlert },
  { id: 'lab', label: 'AI Laboratory', icon: FlaskConical },
  { id: 'history', label: 'Reports & History', icon: History },
] as const
const chartTheme = { axis: '#879ab7', grid: '#233147', teal: '#40dac8', red: '#ff7289', amber: '#f8bb67' }
const tooltip = { background: '#152138', border: '1px solid #2b3b55', borderRadius: 8, color: '#e7f0fc' }

function Panel({ title, detail, actions, children, className = '' }: {
  title: string; detail?: string; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return <section className={'panel ' + className}>
    <header className="panel-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{actions}</header>
    {children}
  </section>
}

function Empty({ children }: { children: ReactNode }) {
  return <div className="empty"><AudioWaveform size={24} aria-hidden /> <div>{children}</div></div>
}

function Badge({ decision }: { decision: Decision }) {
  return <span className={'badge ' + decision}><i />{labels[decision]}</span>
}

function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  return <dialog ref={el => { if (el && !el.open) el.showModal() }} onCancel={close} aria-label={title}>
    <header className="panel-heading"><h2>{title}</h2><button className="icon-button" onClick={close} aria-label="Close dialog"><X size={19} /></button></header>
    {children}
  </dialog>
}

function ReplayControls({ state, scenarios, operate, busy }: {
  state: State; scenarios: Record<string, Scenario>; operate: (command: ReplayCommand) => void; busy: boolean;
}) {
  const [scenario, setScenario] = useState(state.scenario)
  useEffect(() => setScenario(state.scenario), [state.scenario])
  const action = state.status === 'running' ? 'pause' : state.status === 'paused' ? 'resume' : 'start'
  const start = () => operate(action === 'start' ? {action, scenario} : {action})
  return <Panel title="Traffic replay" detail="Offline UNSW-NB15 benchmark flows" className="replay-panel"
    actions={<span className={'badge ' + (state.status === 'running' ? 'normal' : 'neutral')}><i />{state.status}</span>}>
    <div className="replay-form">
      <label>Scenario<select value={scenario} onChange={e => setScenario(e.target.value)}>
        {Object.entries(scenarios).filter(([, info]) => !info.challenge).map(([key, value]) => <option key={key} value={key}>{value.name}</option>)}
        {scenarios[scenario]?.challenge && <option value={scenario}>{scenarios[scenario].name}</option>}
      </select></label>
      <label>Speed<select value={state.speed} onChange={e => operate({action: 'configure', speed: Number(e.target.value)})}>
        {[.25, .5, 1, 2, 4, 8].map(n => <option key={n} value={n}>{n}× speed</option>)}
      </select></label>
    </div>
    <div className="action-row">
      {action !== 'start' && scenario !== state.scenario
        ? <button className="primary" disabled={busy} onClick={() => operate({action: 'start', scenario})}><Play size={15} /> Start selected</button>
        : <button className="primary" disabled={busy || !scenarios[scenario]} onClick={start}>
          {action === 'pause' ? <Pause size={15} /> : <Play size={15} />} {action === 'start' ? 'Start replay' : action === 'pause' ? 'Pause' : 'Resume'}</button>}
      <button className="icon-button bordered" disabled={busy || !['running', 'paused'].includes(state.status)}
        onClick={() => operate({action: 'stop'})} title="Stop replay" aria-label="Stop replay"><Square size={15} /></button>
      <button className="icon-button bordered" disabled={busy} onClick={() => operate({action: 'reset'})} title="Reset replay" aria-label="Reset replay"><RotateCcw size={16} /></button>
    </div>
    <div className="progress" role="progressbar" aria-label="Replay progress" aria-valuenow={state.flows} aria-valuemin={0} aria-valuemax={state.total}>
      <span style={{width: percent(state.total ? state.flows / state.total : 0)}} />
    </div>
    <div className="replay-foot"><span>{state.flows} / {state.total} flows</span><span>{state.profile === 'heldout' ? 'Family excluded model' : 'Full training profile'}</span></div>
    {state.note && <p className="note">{state.note}</p>}
  </Panel>
}

function IncidentList({ items, open, compact = false }: {items: Recent[]; open: (id: number) => void; compact?: boolean}) {
  if (!items.length) return <Empty>Incident activity appears here as flows are flagged.</Empty>
  return <div className="incident-list">
    {items.map(record => <button className="incident-row" key={record.id} onClick={() => open(record.id)}>
      <span className={'alert-icon ' + record.decision}><ShieldAlert size={16} /></span>
      <span className="incident-cell"><strong>{incidentId(record.id)}</strong><small>{deviceNames[record.device] ?? record.device}</small></span>
      <Badge decision={record.decision} />
      {!compact && <span className="incident-status">{record.status}</span>}
      <time>{clock(record.at)}</time><ArrowRight size={15} className="row-arrow" />
    </button>)}
  </div>
}

function CommandCenter({ state, scenarios, operate, busy, open, navigate }: {
  state: State; scenarios: Record<string, Scenario>; operate: (command: ReplayCommand) => void; busy: boolean;
  open: (id: number) => void; navigate: (page: Page) => void;
}) {
  const cards = [
    {title: 'Flows analyzed', value: state.flows, icon: Activity, tone: 'teal'},
    {title: 'Suspicious flows', value: state.suspicious, icon: ShieldAlert, tone: 'red'},
    {title: 'Active incidents', value: state.active_incidents, icon: Bell, tone: 'red'},
    {title: 'Anomaly decisions', value: state.anomalies, icon: AudioWaveform, tone: 'amber'},
    {title: 'Active devices', value: state.active_devices, icon: Network, tone: 'blue'},
    {title: 'Mean inference', value: state.latency_ms === null ? '—' : state.latency_ms.toFixed(1), unit: 'ms', icon: Gauge, tone: 'teal'},
  ]
  return <>
    <div className="stats">{cards.map(({title, value, unit, icon: Icon, tone}) => <article className="stat" key={title}>
      <div className={'stat-icon ' + tone}><Icon size={18} /></div><span>{title}</span>
      <strong>{value.toLocaleString()} {unit && value !== '—' && <small>{unit}</small>}</strong>
    </article>)}</div>
    <div className="overview-grid">
      <Panel title="Traffic activity" detail="Cumulative decisions in the current replay" className="traffic-panel"
        actions={<div className="legend"><span><i />Normal</span><span><i />Flagged</span></div>}>
        {state.chart.length ? <div className="chart tall">
          <ResponsiveContainer><AreaChart data={state.chart} margin={{top: 10, right: 16, bottom: 0, left: -20}}>
            <defs><linearGradient id="normalFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={chartTheme.teal} stopOpacity={.30} /><stop offset="100%" stopColor={chartTheme.teal} stopOpacity=".01" /></linearGradient></defs>
            <CartesianGrid stroke={chartTheme.grid} vertical={false} strokeDasharray="4 5" />
            <XAxis dataKey="index" tick={{fill: chartTheme.axis, fontSize: 11}} axisLine={false} tickLine={false} />
            <YAxis allowDecimals={false} tick={{fill: chartTheme.axis, fontSize: 11}} axisLine={false} tickLine={false} />
            <Tooltip contentStyle={tooltip} labelFormatter={n => 'Flow ' + n} />
            <Area type="monotone" dataKey="normal" name="Normal" stroke={chartTheme.teal} strokeWidth={2} fill="url(#normalFill)" isAnimationActive={false} />
            <Area type="monotone" dataKey="alert" name="Flagged" stroke={chartTheme.red} strokeWidth={2} fill={chartTheme.red} fillOpacity={.08} isAnimationActive={false} />
          </AreaChart></ResponsiveContainer>
        </div> : <div className="chart-placeholder"><Empty><strong>Awaiting traffic</strong><p>Start a replay to see actual model decisions.</p></Empty></div>}
      </Panel>
      <ReplayControls state={state} scenarios={scenarios} operate={operate} busy={busy} />
      <Panel title="Recent incidents" detail="Flagged flows from this replay"
        actions={<button className="text-button" onClick={() => navigate('investigate')}>Investigate <ArrowRight size={15} /></button>}>
        <IncidentList items={state.recent} open={open} compact />
      </Panel>
      <Panel title="Detection engine" detail="Supervised and anomaly scores evaluated independently">
        <div className="engine-list">
          <div><Cpu size={17}/><span><strong>Random Forest</strong><small>Supervised cutoff {state.thresholds.attack.toFixed(3)}</small></span><i /></div>
          <div><Activity size={17}/><span><strong>Isolation Forest</strong><small>Anomaly cutoff {state.thresholds.anomaly.toFixed(3)}</small></span><i /></div>
          <div><Sparkles size={17}/><span><strong>TreeSHAP</strong><small>Per-incident feature contributions</small></span><i /></div>
        </div>
      </Panel>
    </div>
    {state.comparison && state.flows > 0 && <Panel title="Replay comparison" detail="The TTL rule and hybrid detector score the same labeled flows. Review-band cases count as non-alerts here.">
      <div className="table-wrap"><table><thead><tr><th>Detector</th><th>Correct detections</th><th>False alarms</th><th>Missed attacks</th><th>Correct normal</th></tr></thead>
        <tbody>{(['rule', 'hybrid'] as const).map(key => <tr key={key}><td>{key === 'rule' ? 'TTL rule' : 'SentinelAI hybrid'}</td>
          {(['tp', 'fp', 'fn', 'tn'] as const).map(metric => <td key={metric}>{state.comparison?.[key][metric] ?? 0}</td>)}</tr>)}</tbody></table></div>
    </Panel>}
  </>
}

function NetworkMap({ state, open }: { state: State; open: (id: number) => void }) {
  const [selected, setSelected] = useState('gateway')
  const [items, setItems] = useState<Recent[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    api<Incident[]>('/incidents?limit=150').then(history => {
      if (active) setItems(history.filter(record => record.run === state.run && (selected === 'gateway' || record.device === selected)))
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [selected, state.run, state.flows])
  const device = state.devices.find(dev => dev.id === selected)
  const latest = state.chart.at(-1)
  const tone = (dev: Device) => dev.quarantined ? 'quarantine' : dev.high ? 'known' : dev.alerts ? 'anomaly' : 'normal'
  const nodes: Node[] = state.devices.map(dev => ({
    id: dev.id, position: {x: dev.x, y: dev.y}, className: 'network-node ' + tone(dev),
    selected: dev.id === selected, sourcePosition: undefined, draggable: false,
    data: { label: <div><strong>{dev.quarantined ? <LockKeyhole size={14}/> : <Network size={14} />}{dev.name}</strong>
      <small>{dev.quarantined ? 'Simulated quarantine' : dev.role}</small></div> },
  }))
  const edges: Edge[] = state.devices.filter(dev => dev.id !== 'gateway').map(dev => ({
    id: 'e-' + dev.id, source: 'gateway', target: dev.id,
    animated: state.status === 'running' && latest?.device === dev.id && !dev.quarantined,
    style: {stroke: dev.quarantined ? '#a99af6' : dev.high ? chartTheme.red : dev.alerts ? chartTheme.amber : '#3e8392', strokeWidth: 2},
  }))
  return <div className="map-grid">
    <Panel title="University network" detail="Simulated topology. Benchmark records carry no campus device addresses."
      actions={<span className="badge neutral"><i />Simulation</span>}>
      <div className="network-canvas"><ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{padding: .18}}
        zoomOnScroll={false} nodesConnectable={false} onNodeClick={(_, node) => setSelected(node.id)}
        onNodeDoubleClick={(_, node) => setSelected(node.id)} colorMode="dark">
        <Background color="#30435e" gap={22} size={1} /><Controls showInteractive={false} />
      </ReactFlow></div>
      <div className="map-selector">{state.devices.map(dev => <button key={dev.id} className={dev.id === selected ? 'selected' : ''} onClick={() => setSelected(dev.id)}>{dev.name}</button>)}</div>
    </Panel>
    <Panel title={device?.name ?? 'Device details'} detail={device?.role ?? 'Select a device from the topology.'}>
      {device && <>
        <dl className="key-values"><dt>Observed replay flows</dt><dd>{device.flows}</dd><dt>Suspicious flows</dt><dd>{device.alerts}</dd>
          <dt>Device status</dt><dd>{device.quarantined ? 'Simulated quarantine' : device.high ? 'Suspected attack' : device.alerts ? 'Under review' : 'Normal'}</dd></dl>
        <h3>Current run incidents</h3>{error ? <p role="alert">{error}</p> : <IncidentList items={items.slice(0, 8)} open={open} compact />}
      </>}
    </Panel>
  </div>
}

function Investigation({ selected, open, state, ask, update, reportError }: {
  selected: number | null; open: (id: number) => void; state: State; ask: (question: string) => void;
  update: (state: State) => void; reportError: (error: string) => void;
}) {
  const [record, setRecord] = useState<Incident | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setRecord(null)
    setConfirm(false)
    setError('')
    if (selected === null) return
    let active = true
    setLoading(true)
    api<Incident>('/incidents/' + selected).then(data => { if (active) setRecord(data) })
      .catch(e => { if (active) setError(e.message) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [selected])
  async function change(path: string, body: unknown, method?: string) {
    if (!selected) return
    setBusy(true)
    try {
      const data = await api<Incident>('/incidents/' + selected + path, body, method)
      setRecord(current => current?.id === data.id ? data : current)
      update(await api<State>('/state'))
    } catch (e) { reportError((e as Error).message) } finally { setBusy(false); setConfirm(false) }
  }
  const statuses: Partial<Record<Status, Status>> = {Open: 'Acknowledged', Acknowledged: 'Investigating', Investigating: 'Resolved'}
  const next = record && statuses[record.status]
  return <div className="investigation-grid">
    <Panel title="Current replay" detail="Open a detection or select one from Reports & History.">
      <IncidentList items={state.recent} open={open} compact />
    </Panel>
    {!record ? <Panel title="Incident evidence"><Empty>{error || (loading ? 'Loading incident…' : 'Select an incident to see the model evidence and investigation timeline.')}</Empty></Panel> :
      <div className="stack">
        <Panel title={incidentId(record.id) + ' · ' + deviceNames[record.device]} detail={record.source + ' · ' + record.scenario}>
          <div className="incident-tags"><Badge decision={record.decision} /><span className="badge neutral">{record.risk} risk</span><span className="badge neutral">{record.status}</span></div>
          <p>{record.summary}</p>
          <div className="score-grid">
            <div><small>Supervised attack score</small><strong>{record.attack_score.toFixed(3)}</strong><span>Threshold {record.thresholds.attack.toFixed(3)}</span></div>
            <div><small>Isolation Forest anomaly score</small><strong>{record.anomaly_score.toFixed(3)}</strong><span>Threshold {record.thresholds.anomaly.toFixed(3)}</span></div>
          </div>
          <dl className="key-values"><dt>Replay timestamp</dt><dd>{new Date(record.at).toLocaleString()}</dd>
            <dt>Model profile</dt><dd>{record.model_profile === 'heldout' ? 'Family excluded' : 'Full'}</dd>
            <dt>Operating mode at detection</dt><dd>{modes[record.mode]}</dd><dt>TTL rule flagged</dt><dd>{record.rule_flag ? 'Yes' : 'No'}</dd>
            <dt>Predicted family</dt><dd>Family classifier withheld</dd>
            {record.family && <><dt>Benchmark ground truth</dt><dd>{record.family}</dd></>}
            <dt>Quarantine</dt><dd>{record.quarantined ? 'Simulated quarantine applied' : 'Inactive'}</dd>
          </dl>
          <div className="action-row wrap">
            {next && <button disabled={busy} className="primary" onClick={() => change('', {status: next}, 'PATCH')}>
              {next === 'Acknowledged' ? 'Acknowledge' : next === 'Investigating' ? 'Start investigation' : 'Resolve incident'}</button>}
            <button className="secondary" onClick={() => setConfirm(true)} disabled={busy || record.quarantined}><LockKeyhole size={15} /> Simulate quarantine</button>
            <a className="secondary" href={'/api/incidents/' + record.id + '/report.pdf'}><ArrowDownToLine size={15}/> PDF report</a>
            <button className="secondary" onClick={() => ask('Why was this connection flagged?')}><Sparkles size={15}/> Explain with assistant</button>
          </div>
        </Panel>
        {record.explanation && <Panel title="Supervised prediction explanation"
          detail={`TreeSHAP baseline ${record.explanation.base.toFixed(3)} + net contribution ${record.explanation.total.toFixed(3)}. Positive values raise the Random Forest score.`}>
          <div className="shap-list">{record.explanation.shap.map(item => <div key={item.feature}>
            <span><strong>{item.label}</strong><small>{item.feature} · {String(item.value)}</small></span>
            <div className={'effect ' + (item.effect >= 0 ? 'positive' : 'negative')}><i style={{width: Math.min(100, Math.abs(item.effect) * 265) + '%'}} /></div>
            <strong className={item.effect >= 0 ? 'red-text' : 'teal-text'}>{item.effect >= 0 ? '+' : ''}{item.effect.toFixed(3)}</strong>
          </div>)}</div>
        </Panel>}
        <Panel title="Normal traffic comparison" detail="Observed values outside the middle 90% of normal training traffic. These ranges describe the flow independently of the Isolation Forest score.">
          {record.explanation?.normal_comparison.length ? <div className="table-wrap"><table><thead><tr><th>Feature</th><th>Observed</th><th>Normal median</th><th>5th–95th percentile</th></tr></thead>
            <tbody>{record.explanation.normal_comparison.map(item => <tr key={item.feature}><td>{item.label}</td><td>{format(item.value)}</td>
              <td>{format(item.median)}</td><td>{format(item.p05)} – {format(item.p95)}</td></tr>)}</tbody></table></div>
            : <p>No numeric feature fell outside its reference interval.</p>}
        </Panel>
        <Panel title="Recorded flow features"><dl className="key-values">{Object.entries(record.features).map(([key, value]) =>
          <div className="kv-line" key={key}><dt>{key}</dt><dd>{typeof value === 'number' ? format(value, 5) : value}</dd></div>)}</dl></Panel>
        <Panel title="Investigation timeline"><ol className="timeline">{record.timeline.map((event, index) =>
          <li key={index}><strong>{event.action}</strong><time>{new Date(event.at).toLocaleString()}</time></li>)}</ol>
          <h3>Defensive steps</h3><ul className="steps">{record.steps.map(step => <li key={step}>{step}</li>)}</ul>
        </Panel>
      </div>}
    {confirm && record && <Dialog title="Simulate device quarantine" close={() => setConfirm(false)}>
      <p>Mark {deviceNames[record.device]} as quarantined on the simulated network for this run. This action changes the model console only.</p>
      <div className="action-row"><button className="secondary" onClick={() => setConfirm(false)}>Cancel</button>
        <button className="primary" disabled={busy} onClick={() => change('/quarantine', {confirmed: true})}>Confirm simulation</button></div>
    </Dialog>}
  </div>
}

function HistoryPage({ open }: { open: (id: number) => void }) {
  const [items, setItems] = useState<Recent[]>([])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const limit = 20
  const search = new URLSearchParams({q: query.trim()})
  if (status) search.set('status', status)
  const filters = search.toString()
  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const timeout = window.setTimeout(() => {
      api<Incident[]>(`/incidents?${filters}&limit=${limit}&offset=${offset}`).then(data => { if (active) setItems(data) })
        .catch(e => { if (active) setError(e.message) }).finally(() => { if (active) setLoading(false) })
    }, 150)
    return () => { active = false; clearTimeout(timeout) }
  }, [filters, offset])
  return <Panel title="Incident history" detail="Persistent records across replay runs"
    actions={<a className="secondary" href={'/api/incidents.csv?' + filters}><ArrowDownToLine size={16}/> Export CSV</a>}>
    <div className="history-form"><label><Search size={17}/><input value={query} maxLength={80} placeholder="Search by ID, device or decision" aria-label="Search incidents"
      onChange={e => {setQuery(e.target.value); setOffset(0)}} /></label>
      <select aria-label="Incident status" value={status} onChange={e => {setStatus(e.target.value); setOffset(0)}}>
        {['', 'Open', 'Acknowledged', 'Investigating', 'Resolved'].map(value => <option key={value} value={value}>{value || 'All statuses'}</option>)}</select></div>
    {loading ? <Empty>Loading incident history…</Empty> : error ? <p role="alert">{error}</p> : items.length ?
      <IncidentList items={items} open={open} /> : <Empty>No incidents match the current filters.</Empty>}
    <div className="action-row pagination"><button className="secondary" onClick={() => setOffset(offset - limit)} disabled={offset === 0}>Previous</button>
      <span>Page {offset / limit + 1}</span><button className="secondary" disabled={items.length < limit || loading} onClick={() => setOffset(offset + limit)}>Next</button></div>
  </Panel>
}

function Confusion({ result }: { result: Metrics }) {
  return <div className="matrix" aria-label="Confusion matrix">
    <span /><span>Predicted normal</span><span>Predicted alert</span>
    <span>Actual normal</span><strong>{result.tn.toLocaleString()}<small>True negatives</small></strong><strong>{result.fp.toLocaleString()}<small>False alarms</small></strong>
    <span>Actual attack</span><strong>{result.fn.toLocaleString()}<small>Missed attacks</small></strong><strong>{result.tp.toLocaleString()}<small>True positives</small></strong>
  </div>
}

function Laboratory() {
  const [data, setData] = useState<Evaluation | null>(null)
  const [error, setError] = useState('')
  const [scope, setScope] = useState<'validation' | 'official' | 'strict'>('official')
  const [mode, setMode] = useState<Mode>('balanced')
  const [detector, setDetector] = useState<'rule' | 'supervised' | 'anomaly' | 'hybrid'>('hybrid')
  const [gridIndex, setGridIndex] = useState(0)
  const [family, setFamily] = useState(0)
  useEffect(() => {
    let active = true
    api<Evaluation>('/evaluation').then(evidence => {
      if (active) {setData(evidence); setGridIndex(evidence.threshold_grid.findIndex(row => row.threshold === .5))}
    }).catch(e => { if (active) setError(e.message) })
    return () => {active = false}
  }, [])
  if (!data) return <Panel title="Experiment results"><Empty>{error || 'Loading saved evaluation…'}</Empty></Panel>
  const partition = data[scope]
  const result = detector === 'rule' ? partition.rule : partition.modes[mode][detector]
  const point = data.threshold_grid[Math.max(gridIndex, 0)]
  const held = data.held_out[family]
  return <div className="stack">
    <ResearchPilot />
    <div className="lab-grid">
      <Panel title="Evaluation explorer" detail={`${result.n.toLocaleString()} flows · ${data.version}`}>
        <div className="form-grid">
          <label>Partition<select value={scope} onChange={e => setScope(e.target.value as typeof scope)}>
            <option value="official">Official benchmark test</option><option value="strict">Feature-disjoint test</option><option value="validation">Grouped validation</option></select></label>
          <label>Mode<select value={mode} onChange={e => setMode(e.target.value as Mode)}>
            {Object.entries(modes).map(([key, name]) => <option value={key} key={key}>{name}</option>)}</select></label>
          <label>Detector<select value={detector} onChange={e => setDetector(e.target.value as typeof detector)}>
            <option value="hybrid">Hybrid</option><option value="supervised">Random Forest</option>
            <option value="anomaly">Isolation Forest</option><option value="rule">TTL rule</option></select></label>
        </div>
        <Confusion result={result} />
        <div className="mini-metrics">{(['accuracy', 'precision', 'recall', 'f1', 'macro_f1', 'fpr'] as const).map(key =>
          <div key={key}><small>{({fpr:'False-alarm rate', f1:'F1', macro_f1:'Macro F1'} as Record<string, string>)[key] ?? key}</small><strong>{percent(result[key])}</strong></div>)}</div>
        <p className="note">At 1% attack prevalence, projected precision is {result.low_prevalence['0.01'].precision === null ? 'unavailable' : percent(result.low_prevalence['0.01'].precision)} with {Math.round(result.low_prevalence['0.01'].false_alerts_per_10000).toLocaleString()} false alerts per 10,000 flows, assuming fixed rates.</p>
      </Panel>
      <Panel title="Precision–recall curve" detail={`Random Forest · Average precision ${percent(data.pr[scope].average_precision)}`}>
        <div className="chart tall"><ResponsiveContainer><LineChart data={data.pr[scope].points} margin={{top: 10, right: 20, bottom: 25, left: 0}}>
          <CartesianGrid stroke={chartTheme.grid} strokeDasharray="4 5" />
          <XAxis type="number" dataKey="recall" domain={[0, 1]} tickFormatter={percent} stroke={chartTheme.axis} label={{value:'Recall', position:'bottom', fill:chartTheme.axis}} />
          <YAxis type="number" domain={[0, 1]} tickFormatter={percent} stroke={chartTheme.axis} />
          <Tooltip contentStyle={tooltip} formatter={(value: number) => percent(value)} labelFormatter={(value: number) => 'Recall ' + percent(value)} />
          <Line dataKey="precision" name="Precision" dot={false} strokeWidth={2} stroke={chartTheme.teal} isAnimationActive={false} />
        </LineChart></ResponsiveContainer></div>
      </Panel>
    </div>
    <Panel title="Supervised threshold trade-off" detail="Random Forest on grouped validation. Adjusting this explorer leaves live replay settings in place.">
      <label className="slider-label">Attack score cutoff <strong>{point.threshold.toFixed(3)}</strong>
        <input aria-label="Validation attack threshold" type="range" min={0} max={data.threshold_grid.length - 1} value={Math.max(gridIndex, 0)} onChange={e => setGridIndex(Number(e.target.value))} /></label>
      <div className="mini-metrics"><div><small>Recall</small><strong>{percent(point.recall)}</strong></div>
        <div><small>False-alarm rate</small><strong>{percent(point.fpr)}</strong></div>
        <div><small>Missed attacks</small><strong>{point.fn.toLocaleString()}</strong></div>
        <div><small>False alarms</small><strong>{point.fp.toLocaleString()}</strong></div></div>
    </Panel>
    <Panel title="Model comparison" detail="Grouped validation at a 0.5 supervised cutoff. Timings measure batch scoring on the evaluation machine.">
      <div className="table-wrap"><table><thead><tr><th>Model</th><th>F1</th><th>Recall</th><th>False-alarm rate</th><th>Batch ms / flow</th></tr></thead>
        <tbody>{Object.entries(data.model_comparison).map(([name, metric]) => <tr key={name}><td>{name}</td>
          <td>{percent(metric.f1)}</td><td>{percent(metric.recall)}</td><td>{percent(metric.fpr)}</td>
          <td>{metric.batch_predict_ms_per_flow === undefined ? '—' : format(metric.batch_predict_ms_per_flow)}</td></tr>)}</tbody></table></div>
    </Panel>
    <div className="lab-grid">
      <Panel title="Global TreeSHAP importance" detail={`Mean absolute grouped contribution over ${data.shap.sample_n} validation flows`}>
        <div className="chart tall"><ResponsiveContainer><BarChart data={data.shap.importance.slice(0, 8)} layout="vertical" margin={{top: 0, right: 20, left: 5, bottom: 8}}>
          <XAxis type="number" stroke={chartTheme.axis} /><YAxis type="category" dataKey="feature" width={97} stroke={chartTheme.axis} />
          <Tooltip contentStyle={tooltip} /><Bar dataKey="importance" name="Mean |SHAP|" fill={chartTheme.teal} radius={[0, 4, 4, 0]} />
        </BarChart></ResponsiveContainer></div>
      </Panel>
      <Panel title="Held-out attack families" detail="Balanced thresholds. Each family was excluded from fitting and validation.">
        <label>Family<select value={family} onChange={e => setFamily(Number(e.target.value))}>{data.held_out.map((row, index) =>
          <option key={row.family} value={index}>{row.family}</option>)}</select></label>
        <p>{held.attack_n.toLocaleString()} attack flows · {held.normal_n.toLocaleString()} normal flows</p>
        <div className="table-wrap"><table><thead><tr><th>Detector</th><th>Detection rate</th><th>False-alarm rate</th></tr></thead>
          <tbody>{(['supervised', 'anomaly', 'hybrid'] as const).map(name => <tr key={name}><td>{name}</td>
            <td>{percent(held[name].recall)}</td><td>{percent(held[name].fpr)}</td></tr>)}</tbody></table></div>
        <p className="note">{held.rescued} additional attack detections and {held.extra_false_alarms} additional normal alerts versus supervised detection alone.</p>
      </Panel>
    </div>
  </div>
}

type ResearchRate = { fpr: number | null; recall: number | null; unknown_recall?: number | null; unknown_support?: number }
type ResearchPilotData = {
  selected: string; budget: number; strict_test_rows: number; models: (ResearchRate & {name: string})[];
  families: {family: string; count: number}[];
  holdouts: {family: string; supervised: ResearchRate; hybrid: ResearchRate; anomaly: ResearchRate}[];
  selective: {review_budget: number; coverage: number; selective_risk: number | null; recall: number; attack_alert_or_review: number}[];
  reliability: Record<string, {brier: number; ece: number; bins: {mean: number; observed: number}[]}>;
  replay: { decision: Decision; family: string; protocol: string; service: string; state: string;
    known_probability: number; anomaly_percentile: number; entropy: number;
    supervised_shap: {feature: string; value: number}[] }[];
  drift: {window: string; warning: boolean; measures: Record<string, number>}[];
}

const researchNames: Record<string, string> = {
  rf: 'Random Forest', rf_cost: 'Cost-sensitive forest', rf_without_ttl: 'Forest without TTL',
  extra_trees: 'Extra Trees', xgb_standard: 'XGBoost', xgb_benign_cost: 'Cost-sensitive XGBoost',
  lgbm_standard: 'LightGBM', lgbm_benign_cost: 'Cost-sensitive LightGBM',
}
const optionalRate = (value: number | null | undefined) => value == null ? '—' : percent(value)

function ResearchPilot() {
  const [report, setReport] = useState<ResearchPilotData | null>(null)
  const [family, setFamily] = useState(0)
  const [replay, setReplay] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [calibrator, setCalibrator] = useState('raw')
  useEffect(() => {
    let active = true
    api<ResearchPilotData | null>('/research').then(value => { if (active) setReport(value) }).catch(() => {})
    return () => { active = false }
  }, [])
  if (!report) return null
  const example = report.replay[replay]
  const unknown = report.holdouts[family]
  const calibration = report.reliability[calibrator]
  const warnings = report.drift.filter(row => row.warning)
  return <div className="stack">
    <Panel title="Uncertainty-aware IDS pilot" detail={`${report.strict_test_rows.toLocaleString()} feature-disjoint UNSW-NB15 benchmark flows`}>
      <p className="note">Calibrated alert policies were selected on grouped validation data. The rates below are from the historical test benchmark.</p>
      <div className="table-wrap"><table><thead><tr><th>Model</th><th>Test recall</th><th>Test false-alarm rate</th></tr></thead>
        <tbody>{report.models.map(row => <tr key={row.name}><td>{researchNames[row.name] ?? row.name}{row.name === report.selected ? ' · selected' : ''}</td>
          <td>{optionalRate(row.recall)}</td><td>{optionalRate(row.fpr)}</td></tr>)}</tbody></table></div>
      <p className="note">Each row uses the threshold with the lowest validation false-alarm rate at 95% or higher validation recall.</p>
    </Panel>
    <div className="lab-grid">
      {example && <Panel title="Triage replay" detail="Selected examples from recorded benchmark flows scored by the research model">
        <Badge decision={example.decision} />
        <p>{example.protocol} · {example.service} · {example.state}</p>
        <div className="mini-metrics">
          <div><small>Attack probability</small><strong>{percent(example.known_probability)}</strong></div>
          <div><small>Anomaly percentile</small><strong>{percent(example.anomaly_percentile)}</strong></div>
          <div><small>Uncertainty</small><strong>{format(example.entropy)} bits</strong></div>
        </div>
        <div className="action-row wrap">
          <button className="secondary" onClick={() => { setReplay((replay + 1) % report.replay.length); setRevealed(false) }}>Next flow</button>
          {!revealed && <button className="secondary" onClick={() => setRevealed(true)}>Reveal benchmark label</button>}
        </div>
        {revealed && <p>Benchmark label <strong>{example.family}</strong></p>}
        <details><summary>Supervised TreeSHAP contributions</summary>
          <div className="table-wrap"><table><thead><tr><th>Feature</th><th>Contribution</th></tr></thead>
            <tbody>{example.supervised_shap.map(row => <tr key={row.feature}><td>{row.feature}</td><td>{format(row.value)}</td></tr>)}</tbody>
          </table></div>
          <p className="note">These contributions explain the supervised model output before calibration.</p>
        </details>
      </Panel>}
      <Panel title="Probability reliability" detail={`${researchNames[report.selected] ?? report.selected} · Official UNSW-NB15 test`}>
        <label>Calibration<select value={calibrator} onChange={e => setCalibrator(e.target.value)}>
          {Object.keys(report.reliability).map(name => <option value={name} key={name}>{name}</option>)}
        </select></label>
        <p className="note">Brier {format(calibration.brier)} · Calibration error {percent(calibration.ece)}</p>
        <div className="chart"><ResponsiveContainer><LineChart data={calibration.bins}>
          <CartesianGrid stroke={chartTheme.grid} /><XAxis type="number" dataKey="mean" domain={[0, 1]} tickFormatter={percent} />
          <YAxis type="number" domain={[0, 1]} tickFormatter={percent} /><Tooltip contentStyle={tooltip} />
          <Line dataKey="mean" name="Perfect calibration" stroke={chartTheme.axis} isAnimationActive={false} />
          <Line dataKey="observed" name="Observed attack rate" stroke={chartTheme.teal} strokeWidth={2} isAnimationActive={false} />
        </LineChart></ResponsiveContainer></div>
      </Panel>
    </div>
    <div className="lab-grid">
      {unknown && <Panel title="Unseen-family detection" detail={`Validation false-alarm budget ${percent(report.budget)}`}>
        <label>Attack family<select value={family} onChange={e => setFamily(Number(e.target.value))}>
          {report.holdouts.map((row, index) => <option key={row.family} value={index}>{row.family}</option>)}
        </select></label>
        <p>{unknown.supervised.unknown_support?.toLocaleString()} held-out test flows</p>
        <div className="table-wrap"><table><thead><tr><th>Detector</th><th>Held-out recall</th><th>False-alarm rate</th></tr></thead>
          <tbody>{(['supervised', 'anomaly', 'hybrid'] as const).map(name => <tr key={name}><td>{name}</td>
            <td>{optionalRate(unknown[name].unknown_recall)}</td><td>{optionalRate(unknown[name].fpr)}</td></tr>)}</tbody>
        </table></div>
        <details><summary>Attack-family distribution on the feature-disjoint test</summary>
          <div className="chart tall"><ResponsiveContainer><BarChart data={report.families} layout="vertical">
            <XAxis type="number" /><YAxis type="category" dataKey="family" width={110} />
            <Tooltip contentStyle={tooltip} /><Bar dataKey="count" name="Flows" fill={chartTheme.teal} isAnimationActive={false} />
          </BarChart></ResponsiveContainer></div>
        </details>
      </Panel>}
      <Panel title="Human review and drift" detail="Review cases remain in overall detection-rate denominators">
        <div className="table-wrap"><table><thead><tr><th>Review budget</th><th>Test coverage</th><th>Selective risk</th></tr></thead>
          <tbody>{report.selective.map(row => <tr key={row.review_budget}><td>{percent(row.review_budget)}</td>
            <td>{percent(row.coverage)}</td><td>{optionalRate(row.selective_risk)}</td></tr>)}</tbody></table></div>
        <p className="note">{warnings.length} of {report.drift.length - 1} test windows triggered a distribution warning in the simulated shift.</p>
      </Panel>
    </div>
  </div>
}

function Assistant({ incident, prompt, close }: { incident: number | null; prompt: string; close: () => void }) {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<{question: string; answer: string; evidence: string}[]>([])
  const [busy, setBusy] = useState(false)
  async function submit(text: string) {
    if (text.trim().length < 2) return
    setQuestion('')
    setBusy(true)
    try {
      const result = await api<{answer: string; evidence: string}>('/assistant', {question: text.trim(), incident})
      setMessages(old => [...old, {question: text, ...result}])
    } catch (error) {
      setMessages(old => [...old, {question: text, answer: (error as Error).message, evidence: 'Request error'}])
    } finally { setBusy(false) }
  }
  useEffect(() => { if (prompt) void submit(prompt) }, [prompt])
  return <aside className="assistant" aria-label="Security assistant">
    <header><span className="stat-icon teal"><Sparkles size={19}/></span><div><h2>Security assistant</h2><p>Offline · {incident ? incidentId(incident) : 'Current replay'}</p></div>
      <button className="icon-button" onClick={close} aria-label="Close assistant"><X size={19}/></button></header>
    <div className="conversation">{!messages.length && <p className="note">Ask about detections, recent activity or measured false alarms.</p>}
      {messages.map((message, index) => <div className="exchange" key={index}><p>{message.question}</p><article>{message.answer}<small>{message.evidence}</small></article></div>)}
      {busy && <p className="note" role="status">Reading local evidence…</p>}
      {!messages.length && !busy && <div className="prompt-list">{['What happened on the network recently?', 'Which device had the most suspicious activity?', 'Why did the rule produce more false alarms?'].map(text =>
        <button className="secondary" key={text} onClick={() => submit(text)}>{text}</button>)}</div>}
    </div>
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); void submit(question) }}>
      <input value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ask about network activity" maxLength={360} aria-label="Ask the security assistant" />
      <button type="submit" className="primary" disabled={busy || question.trim().length < 2} aria-label="Send question"><Send size={16}/></button>
    </form>
  </aside>
}

function Demo({ state, scenarios, play, reveal, close }: {
  state: State; scenarios: Record<string, Scenario>; play: (key: string) => void; reveal: () => void; close: () => void;
}) {
  const demos = [
    ['normal', 'Normal operation', 'Observe baseline campus traffic and any false alerts.'],
    ['known', 'Known attack', 'Open an incident and inspect its TreeSHAP explanation.'],
    ['unfamiliar', 'Unfamiliar traffic', 'Replay a family excluded during model fitting.'],
    ['mixed', 'Rule versus hybrid', 'Compare correct detections, false alarms and misses on identical flows.'],
  ]
  return <Dialog title="Defending a University Network" close={close}>
    <p>Use recorded benchmark flows to investigate incidents and simulate a response.</p>
    <div className="demo-scenes">{demos.map(([key, title, hint], index) => <button className="demo-scene" key={key}
      disabled={!scenarios[key]} onClick={() => play(key)}><span>{index + 1}</span><div><strong>{title}</strong><small>{hint}</small></div><Play size={16}/></button>)}</div>
    <h3>Jury challenge</h3><p>Choose a scenario and inspect the model decision before revealing the benchmark label.</p>
    <div className="action-row wrap">{[['challenge-normal', 'Normal'], ['challenge-known', 'Known'], ['challenge-unfamiliar', 'Unfamiliar']].map(([key, label]) =>
      <button className="secondary" key={key} disabled={!scenarios[key]} onClick={() => play(key)}>{label}</button>)}</div>
    {state.challenge && <div className="challenge-result">
      {state.truth ? <p>Model decision <strong>{labels[state.truth.decision]}</strong> · Benchmark label <strong>{state.truth.family}</strong></p>
        : <button className="primary" disabled={!state.flows} onClick={reveal}>Reveal benchmark label</button>}</div>}
  </Dialog>
}

function App() {
  const [page, setPage] = useState<Page>(() => location.hash === '#research' ? 'lab' : 'command')
  const [state, setState] = useState<State | null>(null)
  const [scenarios, setScenarios] = useState<Record<string, Scenario>>({})
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [incident, setIncident] = useState<number | null>(null)
  const [demo, setDemo] = useState(false)
  const [assistant, setAssistant] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    let active = true
    let socket: WebSocket
    let retry: number
    const connect = () => {
      const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(scheme + '//' + location.host + '/api/stream')
      socket.onopen = () => { if (active) setConnected(true) }
      socket.onmessage = event => { if (active) setState(JSON.parse(event.data) as State) }
      socket.onclose = () => {
        if (active) {setConnected(false); retry = window.setTimeout(connect, 1500)}
      }
    }
    connect()
    api<State>('/state').then(data => {if (active) setState(current => current ?? data)}).catch(e => {if (active) setError(e.message)})
    api<Record<string, Scenario>>('/scenarios').then(data => {if (active) setScenarios(data)}).catch(e => {if (active) setError(e.message)})
    return () => {active = false; clearTimeout(retry); socket.close()}
  }, [])
  function navigate(next: Page) { setPage(next); setMenu(false); window.scrollTo({top: 0}) }
  function open(id: number) { setIncident(id); navigate('investigate') }
  async function operate(command: ReplayCommand) {
    setBusy(true)
    setError('')
    try {setState(await api<State>('/replay', command))} catch (e) {setError((e as Error).message)} finally {setBusy(false)}
  }
  async function reveal() {
    try { setState(await api<State>('/reveal', {})) } catch (e) { setError((e as Error).message) }
  }
  function ask(text: string) { setPrompt(text); setAssistant(true) }
  const description: Record<Page, string> = {
    command: 'Monitor traffic, review detections and control benchmark replay.',
    map: 'Explore the simulated campus and follow device-level activity.',
    investigate: 'Review the flow, inspect model evidence and record a response.',
    lab: 'Explore reproducible experiments and detector trade-offs.',
    history: 'Search stored incidents, review timelines and export evidence.',
  }
  const title = navigation.find(item => item.id === page)?.label
  return <div className="shell">
    <aside className={'sidebar ' + (menu ? 'expanded' : '')}>
      <a className="brand" href="/" onClick={e => {e.preventDefault(); navigate('command')}}><span><Shield size={25} /></span><div><strong>Sentinel<span>AI</span></strong><small>INTELLIGENT NETWORK DEFENSE</small></div></a>
      <nav aria-label="Main navigation">{navigation.map(({id, label, icon: Icon}) =>
        <button key={id} className={page === id ? 'active' : ''} aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={18}/>{label}</button>)}</nav>
      <div className="sidebar-foot"><span className="stat-icon teal"><Radio size={18}/></span><div><strong>Dataset replay</strong><small>Offline · Synthetic devices</small></div></div>
    </aside>
    <main className="main">
      <header className="topbar">
        <div className="breadcrumb"><button className="icon-button mobile-menu" onClick={() => setMenu(!menu)} aria-expanded={menu} aria-label="Toggle navigation"><Menu size={21}/></button>
          <span>Operations</span><ChevronDown size={13}/><strong>{title}</strong></div>
        <div className="top-actions">
          <span className={'connection ' + (connected ? 'connected' : '')}><i />{connected ? 'Engine online' : 'Connecting'}</span>
          <button className="secondary" disabled={!state} onClick={() => setDemo(true)}><Play size={15}/> Demo mode</button>
          <button className="icon-button bordered" onClick={() => {setPrompt(''); setAssistant(!assistant)}} title="Security assistant" aria-label="Security assistant"><Sparkles size={18}/></button>
        </div>
      </header>
      <div className="workspace">
        <div className="page-head"><div><h1>{title}</h1><p>{description[page]}</p></div>
          {state && <label className="mode-label"><Gauge size={17}/><span>Operating mode</span><select aria-label="Operating mode"
            value={state.mode} disabled={busy} onChange={e => operate({action: 'configure', mode: e.target.value as Mode})}>
            {Object.entries(modes).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>}
        </div>
        {(error || state?.error) && <div className="error" role="alert"><CircleAlert size={19}/>{error || state?.error}<button className="icon-button" onClick={() => setError('')} aria-label="Dismiss message"><X size={17}/></button></div>}
        {!state ? <Empty>Connecting to the local inference engine…</Empty> : <>
          {state.challenge && <div className="challenge-banner"><CircleHelp size={18}/><span>{state.truth
            ? `Challenge result · ${labels[state.truth.decision]} · Ground truth ${state.truth.family}`
            : state.flows ? `Challenge decision · ${labels[state.chart.at(-1)?.decision ?? 'normal']}` : 'Jury challenge running'}</span>
            {!state.truth && <button className="secondary" disabled={!state.flows} onClick={reveal}>Reveal ground truth</button>}</div>}
          {page === 'command' && <CommandCenter state={state} scenarios={scenarios} operate={operate} busy={busy} open={open} navigate={navigate} />}
          {page === 'map' && <NetworkMap state={state} open={open} />}
          {page === 'investigate' && <Investigation selected={incident} open={open} state={state} ask={ask} update={setState} reportError={setError} />}
          {page === 'lab' && <Laboratory />}
          {page === 'history' && <HistoryPage open={open} />}
        </>}
      </div>
    </main>
    {demo && state && <Demo state={state} scenarios={scenarios} play={key => {setDemo(false); navigate('command'); void operate({action:'start', scenario:key, mode:'balanced', speed:4})}}
      reveal={reveal} close={() => setDemo(false)} />}
    {assistant && <Assistant key={prompt + (incident ?? '')} incident={page === 'investigate' ? incident : null} prompt={prompt} close={() => {setAssistant(false); setPrompt('')}} />}
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)
