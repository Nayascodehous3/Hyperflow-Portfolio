import { useEffect, useRef, useState } from 'react'
import { Button, Heading, Textarea } from '@chakra-ui/react'
import { api as modelApi } from '../hyperparameter-tuning/api'
import { DisplayChip } from '../hyperparameter-tuning/DisplayChip'
import { label, modelName } from '../hyperparameter-tuning/RunResults'
import type { Analysis } from '../hyperparameter-tuning/types'
import { createSuite, deleteSuite, encodeCSV, getSuite, listSuites, previewDraft, updateSuite } from './api'
import type { Check, Draft, SavedSuite, Upload } from './api'
import runnableExample from '../../../../demo_fixtures/model_contract_template.py?raw'

export function BenchmarkDesigner({onOpenTuning}: {onOpenTuning: (handoff: {benchmarkSuiteId: string}) => void}) {
  const editor = useRef<HTMLElement>(null)
  const lock = useRef(false)
  const [source, setSource] = useState('')
  const [upload, setUpload] = useState<Upload>()
  const [fileKey, setFileKey] = useState(0)
  const [analysis, setAnalysis] = useState<Analysis>()
  const [modelId, setModelId] = useState('')
  const [saved, setSaved] = useState<SavedSuite[]>([])
  const [editing, setEditing] = useState<SavedSuite>()
  const [name, setName] = useState('')
  const [targets, setTargets] = useState<Record<string, string>>({})
  const [cases, setCases] = useState<Check[]>()
  const [dataset, setDataset] = useState<SavedSuite['dataset']>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const selectable = analysis?.models.filter(model => model.mode !== 'inspect') ?? []
  const selected = selectable.find(model => model.id === modelId)
  const directions = editing?.directions ?? selected?.metrics ?? {}
  const canContinue = editing && name.trim() === editing.name
    && Object.keys(targets).filter(key => targets[key]?.trim()).length === Object.keys(editing.benchmarks).length
    && Object.entries(editing.benchmarks).every(([key, target]) => targets[key]?.trim() && Number(targets[key]) === target)

  useEffect(() => {
    let active = true
    listSuites().then(suites => { if (active) setSaved(suites) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [])

  async function perform(message: string, action: () => Promise<void>) {
    if (lock.current) return
    lock.current = true
    setError(''); setBusy(message)
    try { await action() }
    catch (err) { setError(err instanceof Error ? err.message : 'The benchmark request failed.') }
    finally { lock.current = false; setBusy('') }
  }

  function clearAnalysis() {
    setAnalysis(undefined); setModelId(''); setTargets({}); setCases(undefined); setDataset(undefined)
  }

  function reset() {
    setEditing(undefined); setSource(''); setUpload(undefined); setFileKey(k => k + 1)
    setName(''); setError(''); clearAnalysis()
  }

  function thresholds() {
    const entries = Object.entries(targets).filter(([, value]) => value.trim())
      .map(([key, value]) => [key, Number(value)] as const)
    if (!entries.length || entries.some(([, value]) => !Number.isFinite(value))) {
      throw new Error('Enter at least one finite threshold.')
    }
    return Object.fromEntries(entries)
  }

  function showSuite(suite: SavedSuite) {
    setEditing(suite); setName(suite.name); setDataset(suite.dataset)
    setTargets(Object.fromEntries(Object.entries(suite.benchmarks).map(([key, value]) => [key, String(value)])))
    setCases(Object.entries(suite.benchmarks).map(([metric, target]) => ({
      metric, target, name: metric, direction: suite.directions[metric],
    })))
  }

  const draft: Draft = { source, model_id: modelId, upload }
  const datasetName = dataset?.name ?? upload?.filename ?? selected?.recipe?.dataset?.csv
    ?? selected?.recipe?.dataset?.loader?.split('.').at(-1)?.replace(/^load_/, '')

  return <div className="testing-designer">
    {busy && <p role="status" className="testing-feedback">{busy}…</p>}
    {error && <p role="alert" className="testing-error testing-feedback">{error}</p>}
    <section ref={editor} className="testing-panel testing-editor">
      <div className="testing-panel-title">
        <Heading as="h2" size="md">Model and Dataset</Heading>
        {editing && <DisplayChip tone="blue">Saved configuration</DisplayChip>}
      </div>
      <fieldset disabled={!!busy || !!editing}>
        <label htmlFor="benchmark-code">Python code</label>
        <Textarea id="benchmark-code" className="model-code" rows={6} value={source}
          placeholder="Paste your Python training script" onChange={e => {setSource(e.target.value); clearAnalysis()}}/>
        <div className="model-uploads">
          <label>Upload a Python file<input type="file" accept=".py" onChange={e => {
            const file = e.target.files?.[0]; e.target.value = ''
            if (!file) return
            void perform('Reading script', async () => {
              if (!file.name.toLowerCase().endsWith('.py') || file.size > 1048576) throw new Error('Choose a .py file up to 1 MiB.')
              const next = (await file.text()).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
              if (next !== source && source.trim() && !window.confirm('Replace the Python code in this editor?')) return
              setSource(next); clearAnalysis()
            })
          }}/></label>
          <label>Optional CSV (UTF-8, up to 2 MiB)<input key={fileKey} type="file" accept=".csv" onChange={e => {
            const file = e.target.files?.[0]
            void perform('Reading CSV', async () => {
              setUpload(undefined); setCases(undefined); setDataset(undefined)
              if (file) setUpload(await encodeCSV(file))
            })
          }}/></label>
        </div>
        {!editing && <Button size="sm" className="model-primary" disabled={!source.trim() || !!busy}
          onClick={() => void perform('Analyzing script', async () => {
            const report = await modelApi.analyze(source)
            clearAnalysis(); setAnalysis(report)
            setModelId(report.models.find(model => model.mode !== 'inspect')?.id ?? '')
          })}>Analyze Script</Button>}
        {!editing && <Button size="sm" variant="outline" className="model-secondary" disabled={!!busy}
          onClick={() => {
            if (source.trim() && !window.confirm('Replace the Python code in this editor with the runnable example?')) return
            setSource(runnableExample); setUpload(undefined); setFileKey(k => k + 1); clearAnalysis()
          }}>Load runnable Python example</Button>}
        {analysis && <label className="testing-model-select">Detected model<select value={modelId} onChange={e => {
          setModelId(e.target.value); setTargets({}); setDataset(undefined)
        }}>
          {!selectable.length && <option value="">No executable model detected</option>}
          {selectable.map(model => <option key={model.id} value={model.id}>
            {modelName(model.label)}{selectable.filter(other => other.label === model.label).length > 1 && ` (line ${model.line})`}
          </option>)}
        </select></label>}
        {analysis && !selectable.length && <p role="status" className="testing-muted">
          No executable model was detected. This field needs a Python model script, not command-line examples such as <code>python model.py --failure …</code>.
          Load the runnable example or paste a supported scikit-learn script or HyperFlow model contract, then analyze again.
        </p>}
      </fieldset>
      {(selected || editing || datasetName || !!analysis?.frameworks.length) && <div className="testing-model-summary">
        {(selected || editing) && <strong>{modelName(editing?.model_name ?? selected!.label)}</strong>}
        <div className="run-meta">
          {analysis?.frameworks.map(framework => <DisplayChip key={framework}>{framework}</DisplayChip>)}
          {selected?.recipe?.task === 'classifier' && <DisplayChip>Classification</DisplayChip>}
          {selected?.recipe?.task === 'regressor' && <DisplayChip>Regression</DisplayChip>}
          {datasetName && <DisplayChip>Dataset: {datasetName}</DisplayChip>}
        </div>
      </div>}
    </section>

    <section className="testing-panel testing-benchmark-workflow">
      <div className="testing-thresholds">
        <Heading as="h2" size="md">Performance Benchmarks</Heading>
        <p className="testing-muted">{Object.keys(directions).length
          ? 'Enter a target for each validation metric you want to test.'
          : 'Analyze a script or open a saved suite to see its metrics.'}</p>
        {Object.entries(directions).map(([key, direction]) => <div className="testing-benchmark" key={key}>
          <label htmlFor={'draft-'+key}>{label(key)}</label>
          <DisplayChip>{direction === 'min' ? '≤' : '≥'}</DisplayChip>
          <input id={'draft-'+key} type="number" step="any" placeholder="Optional" disabled={!!busy}
            value={targets[key] ?? ''} onChange={e => {setTargets({...targets, [key]:e.target.value}); setCases(undefined)}}/>
        </div>)}

      </div>
      <div className="testing-preview">
        <div className="testing-panel-title">
          <Heading as="h2" size="md">Generated Tests</Heading>
          {cases && <DisplayChip tone="blue">Ready to run</DisplayChip>}
        </div>
        <Button size="sm" className="model-primary" disabled={(!selected && !editing) || !!busy}
          onClick={() => void perform('Generating suite', async () => {
            const preview = await previewDraft(draft, thresholds())
            setDataset(preview.dataset); setCases(preview.cases)
          })}>Generate Test Suite</Button>
        {cases ? <ul className="testing-cases">{cases.map(check => <li key={check.metric}>
          <span>{label(check.metric)} <DisplayChip>{check.direction === 'min' ? '≤' : '≥'} {check.target}</DisplayChip></span>
        </li>)}</ul> : <p className="testing-muted">Generate a suite to review its checks before saving.</p>}
        <label htmlFor="benchmark-name">Suite name</label>
        <input id="benchmark-name" disabled={!!busy} value={name} maxLength={100} onChange={e => setName(e.target.value)}/>
        <div className="model-actions">
          <Button size="sm" className="model-primary" disabled={!name.trim() || !!busy || (!editing && !cases)}
            onClick={() => void perform('Saving suite', async () => {
              const updated = editing
                ? await updateSuite(editing.id, name, thresholds(), editing.revision)
                : await createSuite(draft, name, thresholds())
              showSuite(updated); setSaved(await listSuites())
            })}>{editing ? 'Save Changes' : 'Save Suite'}</Button>
          {editing && canContinue && <DisplayChip>Saved · Revision {editing.revision}</DisplayChip>}
        </div>
        {editing && <Button size="sm" variant="outline" className="model-secondary" disabled={!canContinue || !!busy}
          onClick={() => onOpenTuning({benchmarkSuiteId: editing.id})}>
          Continue to Hyperparameter Tuning
        </Button>}
      </div>
    </section>

    <section className="testing-panel testing-library">
      <div className="testing-panel-title">
        <Heading as="h2" size="md">Saved Benchmark Suites</Heading>
        <Button size="xs" variant="outline" className="model-secondary" disabled={!!busy} onClick={reset}>New Suite</Button>
      </div>
      {!saved.length && <p className="testing-muted">No saved suites yet.</p>}
      <ul className="testing-suites">{saved.map(suite => <li key={suite.id} data-selected={editing?.id === suite.id}>
        <div className="testing-suite-name">
          <strong>{suite.name}</strong>
          <DisplayChip>Revision {suite.revision}</DisplayChip>
        </div>
        <p className="testing-muted">{modelName(suite.model_name)} · {suite.dataset.name}</p>
        <div className="model-actions">
          <Button size="xs" variant="outline" className="model-secondary" disabled={!!busy}
            aria-label={'Open ' + suite.name} onClick={() => void perform('Loading suite', async () => {
              const stored = await getSuite(suite.id)
              setSource(stored.source); setUpload(stored.upload ?? undefined); setFileKey(k => k + 1)
              setAnalysis(undefined); setModelId(stored.model_id); showSuite(stored)
              editor.current?.scrollIntoView?.({block: 'nearest'})
            })}>Open</Button>
          <Button size="xs" variant="outline" className="model-secondary model-destructive" disabled={!!busy} onClick={() => {
            if (!window.confirm(`Delete benchmark suite "${suite.name}"? Saved experiments will be kept.`)) return
            void perform('Deleting suite', async () => {
              await deleteSuite(suite.id)
              if (editing?.id === suite.id) reset()
              setSaved(await listSuites())
            })
          }} aria-label={'Delete ' + suite.name}>Delete</Button>
        </div>
      </li>)}</ul>
    </section>
  </div>
}
