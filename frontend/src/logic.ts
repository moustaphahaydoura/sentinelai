import type { Decision, Page, Threshold } from './data'
import type { NodeChange } from '@xyflow/react'

export type NodeMeasurements = Record<string, {width: number; height: number}>

export function retainNodeMeasurements(previous: NodeMeasurements, changes: NodeChange[]): NodeMeasurements {
  let next = previous
  for (const change of changes) {
    if (change.type !== 'dimensions' || !change.dimensions) continue
    const {width, height} = change.dimensions
    if (next[change.id]?.width === width && next[change.id]?.height === height) continue
    next = {...next, [change.id]: {width, height}}
  }
  return next
}

export const severityOrder = ['Critical', 'High', 'Medium', 'Low'] as const
export const severityTone = {Critical: 'critical', High: 'known', Medium: 'anomaly', Low: 'neutral'} as const

export function incidentQuery(values: Record<string, string>) {
  const query = new URLSearchParams()
  for (const [key, raw] of Object.entries(values)) {
    const value = raw.trim()
    if (value) query.set(key, value)
  }
  return query.toString()
}

export function scoreExplanation(decision: Decision, attack: number, anomaly: number | null, limits: Threshold, experimental = false) {
  if (experimental) {
    if (decision === 'known') return `Experimental immediate attack alert: the RF score (${attack.toFixed(3)}) crossed the frozen cutoff (${limits.attack}). Validate the finding against independent evidence.`
    if (decision === 'anomaly') return `Anomaly investigation queue: the service IF normal-reference rank (${anomaly?.toFixed(4) ?? 'unavailable'}) crossed ${limits.anomaly}. This is unusualness evidence, separate from immediate attack alerts.`
    if (decision === 'review') return `RF score review queue: the score (${attack.toFixed(3)}) entered the frozen review band (${limits.review} to ${limits.attack}). This case is not an immediate attack alert.`
    return 'No enabled experimental alert or investigation channel was reached. Optional queues may be disabled. A normal decision does not guarantee safe traffic.'
  }
  if (decision === 'known') return `The supervised score (${attack.toFixed(3)}) met the attack cutoff (${limits.attack.toFixed(3)}). Treat this as a suspected attack and validate the evidence.`
  if (decision === 'anomaly') return `The anomaly score (${anomaly?.toFixed(3) ?? 'unavailable'}) met its cutoff (${limits.anomaly.toFixed(3)}), while the supervised score stayed below its attack cutoff. Unusual traffic needs investigation.`
  if (decision === 'review') return `The supervised score entered the review band (${limits.review.toFixed(3)} to ${limits.attack.toFixed(3)}). Neither alert threshold was crossed.`
  return 'Neither alert threshold nor the review band was reached. A normal decision does not guarantee safe traffic.'
}

export function pageRange(offset: number, length: number, total: number) {
  return total === 0 ? '0 incidents' : `${length ? offset + 1 : 0}–${offset + length} of ${total} incidents`
}

export function parseRoute(hash: string, previousIncident: number | null = null): {page: Page; incident: number | null} {
  const [requestedPage, id] = hash.replace(/^#/, '').split('/')
  const page = requestedPage === 'research' ? 'lab' : requestedPage
  const pages = ['command', 'map', 'investigate', 'lab', 'history']
  const incident = page === 'investigate' ? (/^\d+$/.test(id ?? '') && Number.isSafeInteger(Number(id)) && Number(id) > 0 ? Number(id) : null) : previousIncident
  return {page: pages.includes(page) ? page as Page : 'command', incident}
}
