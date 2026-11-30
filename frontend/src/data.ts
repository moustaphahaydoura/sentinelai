export type Decision = 'normal' | 'known' | 'anomaly' | 'review'
export type Mode = 'maximum' | 'balanced' | 'low'
export type Status = 'Open' | 'Acknowledged' | 'Investigating' | 'Resolved'
export type Page = 'command' | 'map' | 'investigate' | 'lab' | 'history'
export type Metrics = {
  accuracy: number; precision: number; recall: number; f1: number; macro_f1: number; fpr: number;
  tp: number; tn: number; fp: number; fn: number; n: number;
  batch_predict_ms_per_flow?: number;
  low_prevalence: Record<string, { precision: number | null; false_alerts_per_10000: number }>;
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
  high: number; quarantined: boolean;
}
export type EventPoint = {
  time: string; index: number; device: string; normal: number; alert: number; anomaly: number;
  decision: Decision; incident: number | null;
}
export type Recent = { id: number; at: string; decision: Decision; device: string; risk: string; status: Status; attack_score: number }
export type Incident = Recent & {
  run: string; scenario: string; source: string; model_profile: string; version: string; mode: Mode;
  thresholds: Threshold; anomaly_score: number; rule_flag: boolean; latency_ms: number; family?: string;
  features: Record<string, number | string>; summary: string; steps: string[]; quarantined: boolean;
  timeline: {at: string; action: string}[];
  explanation?: {
    base: number; total: number; method: string;
    shap: {feature: string; label: string; value: number | string; effect: number}[];
    normal_comparison: {feature: string; label: string; value: number; p05: number; median: number; p95: number}[];
  };
}
export type State = {
  run: string; status: 'idle' | 'running' | 'paused' | 'finished' | 'stopped' | 'error'; scenario: string;
  profile: string; note?: string; mode: Mode; speed: number; total: number; flows: number; anomalies: number;
  suspicious: number; active_incidents: number; active_devices: number; latency_ms: number | null; devices: Device[];
  chart: EventPoint[]; recent: Recent[]; challenge: boolean; error: string | null; thresholds: Threshold;
  truth: {label: number; family: string; decision: Decision; incident: number | null} | null;
  comparison: Record<'rule' | 'hybrid', Partial<Pick<Metrics, 'tp' | 'tn' | 'fp' | 'fn'>>> | null;
}
export type Scenario = { name: string; profile: string; challenge?: boolean; note?: string; family?: string }
export type ReplayCommand = {action: 'start' | 'pause' | 'resume' | 'stop' | 'reset' | 'configure'; mode?: Mode; speed?: number; scenario?: string}
export const labels: Record<Decision, string> = {
  normal: 'Normal', known: 'Suspected attack', anomaly: 'Anomaly', review: 'Needs review',
}
export const modes: Record<Mode, string> = {maximum: 'Maximum detection', balanced: 'Balanced', low: 'Low false alarms'}
export const deviceNames: Record<string, string> = {
  gateway: 'Campus Gateway', library: 'Library Lab', research: 'Research Lab', admin: 'Admin Office', dns: 'DNS Services',
}
export const percent = (n: number) => (100 * n).toFixed(1) + '%'
export const format = (n: number, digits = 3) => Number(n.toPrecision(digits)).toLocaleString()
export const clock = (at: string) => new Date(at).toLocaleTimeString([], { hour12: false })
export const incidentId = (id: number) => 'SA-' + String(id).padStart(5, '0')

export async function api<T>(url: string, body?: unknown, method = 'POST'): Promise<T> {
  const res = await fetch('/api' + url, body === undefined ? undefined : {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Request failed (' + res.status + ').')
  }
  return res.json() as Promise<T>
}
