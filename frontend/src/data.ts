export type Decision = 'normal' | 'known' | 'anomaly' | 'review'
export type Mode = 'maximum' | 'balanced' | 'low'
export type EngineId = 'v1' | 'experimental'
export type EngineInfo = {name: string; version: string; available: boolean; experimental: boolean; error?: string | null; fingerprint?: string}
export type Status = 'Open' | 'Acknowledged' | 'Investigating' | 'Resolved'
export type Page = 'command' | 'map' | 'investigate' | 'lab' | 'history'
export type Severity = 'Critical' | 'High' | 'Medium' | 'Low'
export type Statistics = {total: number; active: number; severities: Record<Severity, number>; statuses: Record<Status, number>}
export type IncidentPage = {items: Recent[]; statistics: Statistics; limit: number; offset: number}
export type ModelCard = {version: string; checksums_verified: boolean; limitations: string[];
  calibration: {deployed: boolean; method: string; official: {raw_brier: number; isotonic_brier: number}; strict: {raw_brier: number; isotonic_brier: number}}}
export type Metrics = {
  accuracy: number; precision: number; recall: number; f1: number; macro_f1: number; fpr: number;
  tp: number; tn: number; fp: number; fn: number; n: number;
  batch_predict_ms_per_flow?: number;
  low_prevalence: Record<string, { precision: number | null; false_alerts_per_10000: number }>;
}
export type ResearchMetric = Pick<Metrics, 'accuracy' | 'precision' | 'recall' | 'f1' | 'fpr' | 'tn' | 'fp' | 'fn' | 'tp' | 'n'>
export type ExperimentalEvidence = {
  scope: string; n: number; canonical_seed: number; version: string; fingerprint: string;
  metrics: Record<EngineId | 'retuned_rf', Record<Mode, ResearchMetric>>;
  budget_points: Record<EngineId | 'retuned_rf', (ResearchMetric & {operation: string})[]>;
  features: string[]; excluded_features: string[]; thresholds: Record<Mode, Threshold & {service_investigation: number}>;
  disclosures: string[]; independent_validation: boolean; experimental_historical_evaluation: boolean;
  confidence_intervals: {candidate: Record<string, number[]>; delta: Record<string, number[]>};
}
export type Threshold = { attack: number; anomaly: number; review: number }
export type Scope = { rule: Metrics; modes: Record<Mode, Record<'supervised' | 'anomaly' | 'hybrid', Metrics>> }
export type Evaluation = {
  version: string; data: Record<string, number>; original: { test: { rule: Metrics; forest: Metrics } };
  model_comparison: Record<string, Metrics>; thresholds: Record<Mode, Threshold>;
  validation: Scope; official: Scope; strict: Scope; threshold_grid: (Metrics & {threshold: number})[];
  pr: Record<'validation' | 'official' | 'strict', {average_precision: number; points: {recall: number; precision: number}[]}>;
  shap: { sample_n: number; importance: {feature: string; importance: number}[] };
  held_out: ({family: string; attack_n: number; normal_n: number; rescued: number; extra_false_alarms: number}
    & Record<'supervised' | 'anomaly' | 'hybrid', Metrics>)[];
  demo: {family: string; selection: string};
}
export type Device = {
  id: string; name: string; role: string; x: number; y: number; flows: number; alerts: number;
  high: number; quarantined: boolean; active_incidents: number; severity: Severity | null;
}
export type EventPoint = {
  time: string; index: number; device: string; normal: number; alert: number; anomaly: number; immediate: number; review: number;
  decision: Decision; incident: number | null;
}
export type Recent = { id: number; at: string; decision: Decision; device: string; risk: string; severity: Severity; status: Status; attack_score: number; experimental?: boolean }
export type Incident = Recent & {
  run: string; scenario: string; source: string; model_profile: string; version: string; mode: Mode;
  thresholds: Threshold; anomaly_score: number | null; rule_flag: boolean; latency_ms: number; family?: string;
  engine?: EngineId; experimental?: boolean; queue?: string; immediate_alert?: boolean;
  review_enabled?: boolean; service_investigation_enabled?: boolean;
  anomaly_context?: {service: string; reference: string; normal_reference_rows: number} | null;
  features: Record<string, number | string>; summary: string; steps: string[]; quarantined: boolean;
  severity_reason: string;
  timeline: {at: string; action: string}[];
  explanation?: {
    base: number; total: number; method: string; engine?: EngineId; version?: string; normal_reference_note?: string;
    shap: {feature: string; label: string; value: number | string; effect: number}[];
    normal_comparison: {feature: string; label: string; value: number; p05: number; median: number; p95: number}[];
  };
}
export type State = {
  engine: EngineId; engines: Record<EngineId, EngineInfo>; model_version: string; experimental: boolean;
  review_enabled: boolean; service_investigation_enabled: boolean; immediate_alerts: number; review_cases: number;
  engine_comparison: Record<EngineId, Partial<Pick<Metrics, 'tp' | 'tn' | 'fp' | 'fn'>> & {flows?: number; review?: number; anomaly?: number}> | null;
  run: string; status: 'idle' | 'running' | 'paused' | 'finished' | 'stopped' | 'error'; scenario: string;
  profile: string; note?: string; mode: Mode; speed: number; total: number; flows: number; anomalies: number;
  suspicious: number; active_incidents: number; active_devices: number; latency_ms: number | null; devices: Device[];
  chart: EventPoint[]; recent: Recent[]; challenge: boolean; error: string | null; thresholds: Threshold;
  statistics: Statistics;
  truth: {label: number; family: string; decision: Decision; incident: number | null} | null;
  comparison: Record<'rule' | 'hybrid', Partial<Pick<Metrics, 'tp' | 'tn' | 'fp' | 'fn'>>> | null;
}
export type Scenario = { name: string; profile: string; challenge?: boolean; note?: string; family?: string }
export type ReplayCommand = {action: 'start' | 'pause' | 'resume' | 'stop' | 'reset' | 'configure'; mode?: Mode; speed?: number; scenario?: string; engine?: EngineId; review?: boolean; service_investigation?: boolean}
export const labels: Record<Decision, string> = {
  normal: 'Normal', known: 'Suspected attack', anomaly: 'Anomaly', review: 'Needs review',
}
export function channelLabel(decision: Decision, experimental = false) {
  return experimental ? ({normal: 'Normal', known: 'Immediate attack alert', anomaly: 'Anomaly investigation', review: 'RF score review'} as const)[decision] : labels[decision]
}
export const modes: Record<Mode, string> = {maximum: 'Maximum detection', balanced: 'Balanced', low: 'Low false alarms'}
export const deviceNames: Record<string, string> = {
  gateway: 'Campus Gateway', library: 'Library Lab', research: 'Research Lab', admin: 'Admin Office', dns: 'DNS Services',
}
export const percent = (n: number) => (100 * n).toFixed(1) + '%'
export const format = (n: number, digits = 3) => n.toLocaleString(undefined, {maximumSignificantDigits: digits})
export const clock = (at: string) => new Date(at).toLocaleTimeString([], { hour12: false })
export const incidentId = (id: number) => 'SA-' + String(id).padStart(5, '0')

export async function api<T>(url: string, body?: unknown, method = 'POST', signal?: AbortSignal): Promise<T> {
  const controller = new AbortController()
  const cancel = () => controller.abort()
  if (signal?.aborted) cancel()
  signal?.addEventListener('abort', cancel, {once: true})
  const timeout = setTimeout(cancel, 30_000)
  try {
    const res = await fetch('/api' + url, {
      signal: controller.signal, credentials: 'same-origin',
      ...(body === undefined ? {} : {method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => null)
      const detail = Array.isArray(data?.detail) ? data.detail.map((item: {msg?: string}) => item.msg).filter(Boolean).join('; ') : data?.detail
      throw new Error(typeof detail === 'string' ? detail : 'Request failed (' + res.status + '). Please retry.')
    }
    return await res.json() as T
  } catch (error) {
    if (signal?.aborted) throw error
    if (controller.signal.aborted) throw new Error('The local engine took too long to respond. Please retry.')
    if (error instanceof TypeError) throw new Error('Cannot reach the local engine. Check that launch.ps1 is running.')
    throw error
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', cancel)
  }
}
