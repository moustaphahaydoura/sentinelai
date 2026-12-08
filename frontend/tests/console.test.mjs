import {afterEach, test} from 'node:test'
import assert from 'node:assert/strict'
import {api, channelLabel, format, incidentId, labels, percent} from '../src/data.ts'
import {incidentQuery, pageRange, parseRoute, retainNodeMeasurements, scoreExplanation, severityOrder} from '../src/logic.ts'

const originalFetch = globalThis.fetch
afterEach(() => {globalThis.fetch = originalFetch})

test('network node dimensions survive fresh live snapshots and unrelated selection changes', () => {
  const measured = retainNodeMeasurements({}, [
    {id: 'gateway', type: 'dimensions', dimensions: {width: 178, height: 98}},
    {id: 'library', type: 'dimensions', dimensions: {width: 178, height: 98}},
  ])
  const afterSelection = retainNodeMeasurements(measured, [{id: 'library', type: 'select', selected: true}])
  assert.strictEqual(afterSelection, measured)
  const freshSnapshot = ['gateway', 'library'].map(id => ({id, data: {flows: 12}, measured: afterSelection[id]}))
  assert.ok(freshSnapshot.every(node => node.measured.width > 0 && node.measured.height > 0))
})

test('network resize updates only the affected dimensions and avoids feedback renders', () => {
  const original = {gateway: {width: 178, height: 98}, library: {width: 178, height: 98}}
  assert.strictEqual(retainNodeMeasurements(original, [{id: 'gateway', type: 'dimensions', dimensions: original.gateway}]), original)
  const resized = retainNodeMeasurements(original, [{id: 'gateway', type: 'dimensions', dimensions: {width: 178, height: 120}}])
  assert.equal(resized.gateway.height, 120)
  assert.strictEqual(resized.library, original.library)
  assert.equal(original.gateway.height, 98)
})

test('incident filters omit empty values and encode special characters safely', () => {
  const query = new URLSearchParams(incidentQuery({q: ' SA-00010 & more ', status: '', severity: 'Critical', run: 'abc'}))
  assert.equal(query.get('q'), 'SA-00010 & more')
  assert.equal(query.get('severity'), 'Critical')
  assert.equal(query.has('status'), false)
  assert.equal([...query].length, 3)
})

test('exact last page and empty pagination have accurate counts', () => {
  assert.equal(pageRange(0, 0, 0), '0 incidents')
  assert.equal(pageRange(20, 4, 24), '21–24 of 24 incidents')
  assert.equal(pageRange(0, 20, 20), '1–20 of 20 incidents')
})

test('incident links survive reload and reject invalid routes and identifiers', () => {
  assert.deepEqual(parseRoute('#investigate/12'), {page: 'investigate', incident: 12})
  assert.deepEqual(parseRoute('#lab'), {page: 'lab', incident: null})
  assert.deepEqual(parseRoute('#map', 12), {page: 'map', incident: 12})
  assert.deepEqual(parseRoute('#unknown'), {page: 'command', incident: null})
  for (const id of ['-1', '0', 'abc', '1e3', '9007199254740992']) assert.equal(parseRoute('#investigate/' + id).incident, null)
})

test('AI explanations distinguish supervised, anomaly and review evidence', () => {
  const limits = {attack: .8, anomaly: .6, review: .7}
  assert.match(scoreExplanation('known', .8, .5, limits), /suspected attack/)
  assert.match(scoreExplanation('anomaly', .2, .6, limits), /supervised score stayed below/)
  assert.match(scoreExplanation('review', .75, .5, limits), /Neither alert threshold/)
  assert.match(scoreExplanation('normal', .2, .5, limits), /does not guarantee safe/)
  assert.deepEqual(severityOrder, ['Critical', 'High', 'Medium', 'Low'])
})

test('experimental channels and uncomputed anomaly evidence stay distinct', () => {
  const limits = {attack:.74225, review:.7141649689767445, anomaly:.9953020134228188}
  assert.equal(channelLabel('known', true), 'Immediate attack alert')
  assert.equal(channelLabel('anomaly', true), 'Anomaly investigation')
  assert.equal(channelLabel('review', true), 'RF score review')
  assert.equal(channelLabel('known'), labels.known)
  assert.match(scoreExplanation('known', .8, null, limits, true), /frozen cutoff \(0.74225\)/)
  assert.match(scoreExplanation('anomaly', .2, .999, limits, true), /separate from immediate attack alerts/)
  assert.match(scoreExplanation('review', .72, null, limits, true), /not an immediate attack alert/)
  assert.match(scoreExplanation('normal', .2, null, limits, true), /queues may be disabled/)
})

test('display formatting keeps incident identity and detector labels distinct', () => {
  assert.equal(incidentId(42), 'SA-00042')
  assert.equal(percent(.0947), '9.5%')
  assert.equal(labels.known, 'Suspected attack')
  assert.equal(labels.anomaly, 'Anomaly')
  assert.notEqual(format(.0000012), '0')
  assert.notEqual(format(.00000000001), '0')
})

test('API read uses same-origin credentials and supports cancellation', async () => {
  globalThis.fetch = async (url, options) => {
    assert.equal(url, '/api/state')
    assert.equal(options.credentials, 'same-origin')
    assert.equal(options.method, undefined)
    assert.ok(options.signal instanceof AbortSignal)
    return new Response(JSON.stringify({status: 'idle'}))
  }
  assert.deepEqual(await api('/state'), {status: 'idle'})
})

test('API mutations send an explicit JSON body and HTTP verb', async () => {
  globalThis.fetch = async (url, options) => {
    assert.equal(options.method, 'DELETE')
    assert.equal(options.headers['Content-Type'], 'application/json')
    assert.deepEqual(JSON.parse(options.body), {confirmed: true})
    return new Response(JSON.stringify({quarantined: false}))
  }
  assert.equal((await api('/incidents/1/quarantine', {confirmed: true}, 'DELETE')).quarantined, false)
})

test('API validation details become useful errors', async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({detail: [{msg: 'Start must precede end'}]}), {status: 422})
  await assert.rejects(api('/incidents'), /Start must precede end/)
})

test('API handles text errors and storage failures', async () => {
  globalThis.fetch = async () => new Response('Unavailable', {status: 503})
  await assert.rejects(api('/state'), /503/)
  globalThis.fetch = async () => new Response(JSON.stringify({detail: 'Incident storage is temporarily unavailable.'}), {status: 503})
  await assert.rejects(api('/incidents'), /storage is temporarily unavailable/)
})

test('API reports lost local connectivity without exposing a browser TypeError', async () => {
  globalThis.fetch = async () => {throw new TypeError('Failed to fetch')}
  await assert.rejects(api('/state'), /Check that launch.ps1 is running/)
})

test('API respects a cancelled view request', async () => {
  const controller = new AbortController()
  controller.abort()
  globalThis.fetch = async (_, options) => {options.signal.throwIfAborted()}
  await assert.rejects(api('/incidents', undefined, 'GET', controller.signal), {name: 'AbortError'})
})


test('research shortcut shares the same router as page and incident links', () => {
  assert.deepEqual(parseRoute('#research'), {page: 'lab', incident: null})
  assert.deepEqual(parseRoute('#research', 42), {page: 'lab', incident: 42})
  assert.deepEqual(parseRoute('#lab'), {page: 'lab', incident: null})
  assert.deepEqual(parseRoute('#investigate/42'), {page: 'investigate', incident: 42})
})
