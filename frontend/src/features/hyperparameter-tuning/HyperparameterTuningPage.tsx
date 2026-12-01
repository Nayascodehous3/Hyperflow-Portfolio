import { useRef, useState } from 'react'
import { Button, Heading, Stack, Text, Textarea } from '@chakra-ui/react'
import { HistoryTable } from './HistoryTable'
import { api } from './api'
import { label, modelName, short, Parameters, ParameterChanges, RunResults } from './RunResults'
import type { Analysis, Comparison, Model, Proposal, Row, Run, Summary } from './types'
import contractTemplate from '../../../../demo_fixtures/model_contract_template.py?raw'
import '../ai-assistant/assistant.css'
import './tuning.css'

const normalizeSource = (value: string) => value.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')

function canRecommend(run: Run) {
  return Number.isFinite(run.validation_metrics[run.primary_metric])
}

export default function HyperparameterTuningPage() {
  const [tab, setTab] = useState<'tune'|'history'>('tune')
  const [source, setSource] = useState('')
  const [csv,setCsv] = useState<File>()
  const [analysis, setAnalysis] = useState<Analysis>()
  const [modelId, setModelId] = useState('')
  const [metric, setMetric] = useState('')
  const [accuracyThreshold, setAccuracyThreshold] = useState('')
  const [f1Threshold, setF1Threshold] = useState('')
  const [trust, setTrust] = useState(false)
  const [run, setRun] = useState<Run>()
  const [resume, setResume] = useState<Run>()
  const [summary, setSummary] = useState<Summary>()
  const [csvInputKey, setCsvInputKey] = useState(0)
  const [proposal, setProposal] = useState<Proposal>()
  const [history, setHistory] = useState<Row[]>([])
  const [detail, setDetail] = useState<Run>()
  const [comparison, setComparison] = useState<Comparison>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const lock = useRef(false)
  const selected = analysis?.models.find(m => m.id === modelId)

  async function perform(label: string, action: () => Promise<void>) {
    if (lock.current) return
    lock.current = true
    setBusy(label)
    setError('')
    try { await action() }
    catch (err) { setError(err instanceof Error ? err.message : 'The operation failed. Please try again.') }
    finally { lock.current = false; setBusy('') }
  }
  function resetRun() {
    setRun(undefined); setSummary(undefined); setProposal(undefined); setTrust(false)
  }
  function edit(value: string) {
    setSource(normalizeSource(value))
    setAnalysis(undefined); setModelId(''); setMetric(''); setError(''); resetRun()
    setAccuracyThreshold(''); setF1Threshold('')
  }
  function select(model?: Model) {
    setModelId(model?.id ?? '')
    setMetric(Object.keys(model?.metrics ?? {})[0] ?? '')
    resetRun()
    setAccuracyThreshold(''); setF1Threshold('')
  }
  function resumeModel(record: Run, report: Analysis) {
    if (record.source_digest !== report.source_digest) throw new Error('This source differs from the saved experiment. Load its original script and analyze again.')
    const candidates = report.models.filter(m => m.mode !== 'inspect' && m.label === record.model_name)
    const model = candidates.find(m => m.id === record.validation_entry?.id) ?? (candidates.length === 1 ? candidates[0] : undefined)
    if (!model) throw new Error('The saved model could not be identified in this script.')
    if (!model.metrics?.[record.primary_metric]) throw new Error('The original optimization metric is unavailable.')
    return model
  }
  function attach(record: Run, model: Model, cmp: Comparison) {
    select(model); setMetric(record.primary_metric); setRun(record); setSummary(cmp); setResume(undefined)
    setCsv(undefined); setCsvInputKey(k => k + 1)
    setTab('tune')
  }
  function analyze() {
    void perform('Analyzing script', async () => {
      const report = await api.analyze(source)
      setAnalysis(report)
      if (resume) attach(resume, resumeModel(resume, report), await api.compare(resume.run_id))
      else select(report.models.find(m => m.mode !== 'inspect') ?? report.models[0])
    })
  }
  function train() {
    if (!analysis || !selected || !trust || (run && !proposal)) return
    const benchmarks = Object.fromEntries(Object.entries(run?.benchmarks ?? {}).map(([name, result]) => [name, result.threshold])) as Record<string, number>
    if (accuracyThreshold !== '' && selected.metrics?.accuracy) benchmarks.accuracy = Number(accuracyThreshold)
    if (f1Threshold !== '' && selected.metrics?.f1_score) benchmarks.f1_score = Number(f1Threshold)
    const body = {source, model_id: selected.id, source_digest: analysis.source_digest, metric,
      benchmarks,
      approved: true as const, trust_contract: selected.mode === 'contract'}
    void perform(run ? 'Running approved changes' : 'Running model', async () => {
      let upload
      if (!run && csv) {
        const bytes = new Uint8Array(await csv.arrayBuffer())
        let binary = ''
        for (let i=0; i<bytes.length; i+=8192) binary += String.fromCharCode(...bytes.subarray(i,i+8192))
        upload = {filename:csv.name, base64:btoa(binary)}
      }
      const result = run && proposal ? await api.rerun(run.run_id, proposal.proposal_id, body) : await api.baseline({...body,upload})
      setProposal(undefined); setSummary(result)
      setRun(undefined)
      try { setRun(await api.detail(result.run_id)) }
      catch { throw new Error('Run ' + short(result.run_id) + ' was saved. Open Experiment History to load its results.') }
    })
  }
  function historyTab() {
    setTab('history'); setDetail(undefined); setComparison(undefined)
    void perform('Loading history', async () => setHistory((await api.history()).reverse()))
  }
  function openRun(id: string, rankingMetric?: string) {
    void perform('Loading run', async () => {
      const [record, cmp] = await Promise.all([api.detail(id), api.compare(id, rankingMetric)])
      if (tab !== 'history') setHistory((await api.history()).reverse())
      setTab('history'); setDetail(record); setComparison(cmp)
    })
  }
  function remove(id?:string) {
    const message = id ? 'Delete run '+short(id)+'? Runs that depend on it must be deleted first.' : 'Permanently clear all runs, proposals and saved CSVs?'
    if (!window.confirm(message)) return
    void perform('Deleting history', async () => {
      await api.remove(id)
      setDetail(undefined); setComparison(undefined); setProposal(undefined)
      if (!id || id === run?.run_id) resetRun()
      if (!id || id === resume?.run_id) setResume(undefined)
      setHistory((await api.history()).reverse())
      if (id && run && id !== run.run_id) {
        const fresh = await api.compare(run.run_id)
        setSummary(current => ({...current, ...fresh}))
      }
    })
  }
  function continueRun(record: Run) {
    const storedSource = record.script_source
    const existing = analysis?.source_digest === record.source_digest ? analysis : undefined
    if (!existing && source.trim() && source !== storedSource
        && !window.confirm('Replace the Python code currently in the editor with the script for this run?')) return

    if (existing || storedSource) {
      void perform('Restoring run', async () => {
        const report = existing ?? await api.analyze(storedSource!)
        const model = resumeModel(record, report)
        const cmp = detail?.run_id === record.run_id && comparison?.comparison_metric === record.primary_metric ? comparison : await api.compare(record.run_id)
        if (!existing) setSource(storedSource!)
        setAnalysis(report)
        attach(record, model, cmp)
      })
      return
    }
    setCsv(undefined); setCsvInputKey(k => k + 1)
    setTab('tune')
    edit(''); setResume(record)
  }
  return <div className="tuning-page">
    <header className="page-heading"><Heading as="h1" tabIndex={-1}>Hyperparameter Tuning</Heading>
      <Text>Evaluate your Python model and compare approved hyperparameter changes.</Text></header>
    <div className="assistant-modes" role="group" aria-label="Tuning view">
      <Button size="sm" disabled={!!busy} aria-pressed={tab==='tune'} onClick={() => {setTab('tune'); setError('')}}>Tune Model</Button>
      <Button size="sm" disabled={!!busy} aria-pressed={tab==='history'} onClick={historyTab}>Experiment History</Button>
    </div>
    {busy && <p role="status">{busy}...</p>}
    {error && <p className="assistant-error" role="alert">{error}</p>}
    {tab === 'history' ? <section className="assistant-panel tuning-results">
      <Heading as="h2" size="md">Saved runs</Heading>
      {!history.length && !busy && !error && <Text>No saved runs yet.</Text>}
      {history.length > 0 && <fieldset disabled={!!busy}>
        <HistoryTable rows={history} selected={detail?.run_id} open={openRun}/>
        <Button size="sm" variant="outline" onClick={()=>remove()}>Clear all history</Button></fieldset>}
      {detail && <><Heading as="h3" size="md" className="tuning-section-heading">Run details</Heading>
        <RunResults run={detail} comparison={comparison} open={openRun}/><details><summary>Hyperparameters</summary><Parameters params={detail.hyperparameters}/></details>
        <Button variant="outline" disabled={!!busy} onClick={()=>remove(detail.run_id)}>Delete selected run</Button>
        {canRecommend(detail) ? <Button disabled={!!busy} onClick={() => continueRun(detail)}>Continue Optimizing</Button>
          : <Text>AI recommendations require a measured score for the selected validation objective.</Text>}</>}
    </section> : <div className="assistant-grid">
      <section className="assistant-panel"><Heading as="h2" size="md">Model Configuration</Heading>
        <fieldset disabled={!!busy}><Stack gap="4" mt="4">
          {resume && <div><p>Load the original script for {short(resume.run_id)} to continue.</p>
            <Button size="xs" onClick={() => {setResume(undefined); setError('')}}>Cancel resume</Button></div>}
          <label htmlFor="tuning-code">Python code</label>
          <Textarea id="tuning-code" className="assistant-editor" rows={9} value={source} onChange={e => edit(e.target.value)} placeholder="Paste your Python training script"/>
          <div className="tuning-contract-template"><Button size="sm" variant="outline" onClick={() => {
            if (source.trim() && !window.confirm('Replace the Python code currently in the editor with the runnable contract example?')) return
            edit(contractTemplate)
          }}>Load runnable contract example</Button><Text className="assistant-muted">Use this as a starting point for custom models HyperFlow cannot infer automatically.</Text></div>
          <label>Upload a Python file<input type="file" accept=".py" onChange={e => {
            const file = e.target.files?.[0]; e.target.value=''
            if (file) void perform('Reading script', async () => {
              if (!file.name.toLowerCase().endsWith('.py') || file.size > 1048576) throw new Error('Choose a .py file up to 1 MiB.')
              const incoming = normalizeSource(await file.text())
              if (incoming === source) return
              if (source.trim() && !window.confirm('Replace the Python code currently in the editor with this file?')) return
              edit(incoming)
            })
          }}/></label>
          <label>Optional CSV (UTF-8, up to 2 MiB)<input key={csvInputKey} type="file" accept=".csv" disabled={!!run || !!resume} onChange={e=>{
            const file=e.target.files?.[0]
            if (file && (!file.name.toLowerCase().endsWith('.csv') || !file.size || file.size>2097152)) {
              e.target.value=''; setCsv(undefined); setError('Choose a nonempty CSV up to 2 MiB.'); return
            }
            setCsv(file); edit(source)
          }}/></label>
          {run?.dataset?.source === 'upload' && <Text>Using saved CSV: {run.dataset.name}</Text>}
          {csv && !run && <Text>Use pd.read_csv("uploaded.csv") in your script. The saved run retains {csv.name}.</Text>}
          <Button className="assistant-submit" disabled={!source.trim()} onClick={analyze}>Analyze Script</Button>
          {analysis && <>
            <Text className="assistant-muted">Script analysis identifies supported models, datasets, metrics, and tunable settings. It does not train or score the model. Review the detected setup, set any project targets, approve execution, and choose <strong>Run Model</strong> to get measured validation and holdout scores.</Text>
            <Text>{analysis.frameworks.join(', ')}{!analysis.models.length && ' - No supported model detected.'}</Text>
            {analysis.models.length > 0 && <label>Detected model<select disabled={!!resume} value={modelId} onChange={e => select(analysis.models.find(m => m.id===e.target.value))}>
              {analysis.models.map(m => <option key={m.id} value={m.id}>{modelName(m.label)}{analysis.models.filter(item => item.label === m.label).length > 1 && m.line && ` (line ${m.line})`}</option>)}</select></label>}
            {selected?.params && <details><summary>Detected hyperparameters</summary><Parameters params={selected.params}/></details>}
            {selected?.reason && <Text>{selected.reason}</Text>}
            {selected?.mode === 'contract' && <div className="tuning-contract-notice">
              <strong>Custom model execution contract selected</strong>
              <Text>This script’s <code>prepare_data</code>, <code>create_model</code>, <code>train</code>, and <code>evaluate</code> functions define how HyperFlow will run it and calculate scores.</Text>
              {analysis.contract_execution_enabled === false && <Text role="alert">Contract execution is disabled in the backend. Restart FastAPI with <code>HYPERFLOW_TRUST_LOCAL_CONTRACTS=1</code> to enable approved local scripts. The script runs with the backend user’s permissions, so only enable this for code you trust.</Text>}
            </div>}
            {analysis.frameworks.some(name => ['torch', 'xgboost', 'tensorflow'].includes(name)) && <Text className="assistant-muted">This script uses {analysis.frameworks.filter(name => ['torch', 'xgboost', 'tensorflow'].includes(name)).join(', ')}. Install the framework packages in the backend virtual environment before running it; optional packages are listed in <code>backend/requirements-ml-extras.txt</code> (TensorFlow must be installed separately for your platform).</Text>}
            {analysis.unresolved.length > 0 && <div className="tuning-analysis-notes">
              <Text><strong>Automatic inspection notes.</strong> These identify syntax or library calls the automatic parser cannot interpret; they are not Python runtime errors. A selected execution contract supplies the model’s actual run and scoring steps.</Text>
              {analysis.unresolved.map(reason => <Text key={reason}>{reason}</Text>)}
            </div>}
            {selected && selected.mode !== 'inspect' && <>
              <label>Optimization metric<select value={metric} disabled={!!run || !!resume} onChange={e => setMetric(e.target.value)}>
                {Object.keys(selected.metrics ?? {}).map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>
              <div className="tuning-benchmarks"><strong>Optional model-test thresholds</strong><Text>Runs below these minimum test scores will be marked failed. Leave blank to report scores without a pass/fail threshold.</Text>
                <div className="field-grid">
                  {selected.metrics?.accuracy && <label>Minimum accuracy (0–1)<input type="number" min="0" max="1" step="0.01" value={accuracyThreshold} onChange={e=>setAccuracyThreshold(e.target.value)} placeholder="e.g. 0.80"/></label>}
                  {selected.metrics?.f1_score && <label>Minimum F1 score (0–1)<input type="number" min="0" max="1" step="0.01" value={f1Threshold} onChange={e=>setF1Threshold(e.target.value)} placeholder="e.g. 0.80"/></label>}
                </div>
              </div>
              <label><input type="checkbox" checked={trust} onChange={e => setTrust(e.target.checked)}/> I trust this script and approve local execution.</label>
              {!run && <Button className="assistant-submit" disabled={!trust || !metric || !!resume || (selected.mode === 'contract' && analysis.contract_execution_enabled === false)} onClick={train}>Run Model</Button>}
            </>}
          </>}
        </Stack></fieldset>
      </section>
      <section className="assistant-panel"><Heading as="h2" size="md">Results</Heading>
        <div className="assistant-results" aria-busy={!!busy}>
          {!run && <Text className="assistant-muted">After script analysis and your approval, Run Model executes the selected configuration and reports measured validation and holdout scores here. You can then request an AI proposal informed by that run and the saved experiment history.</Text>}
          {run && <><RunResults run={run} comparison={summary} open={openRun}/>
            {summary?.parameter_changes && <section><h3>Applied changes</h3><ParameterChanges changes={summary.parameter_changes}/></section>}
            {!proposal && (canRecommend(run) ? <><Text>Get a tuning proposal from the configured AI service using this run’s validation scores, hyperparameters, and comparable experiment history. The proposal is untested; review it and choose Approve &amp; Run to measure the result.</Text><Button className="assistant-submit" disabled={!!busy} onClick={() => void perform('Generating tuning recommendation', async () => setProposal(await api.recommend(run.run_id)))}>
              {run.source !== 'BASELINE' ? 'Get another tuning recommendation' : 'Get tuning recommendation'}</Button>
              </> : <Text>AI recommendations require a measured score for the selected validation objective.</Text>)}
          </>}
          {proposal && run && <><h3>Proposed changes</h3>
            {proposal.demo_mode && <p className="assistant-error" role="status">AI provider unavailable. This is an explanation-only fallback; no model-specific parameter changes were generated. Configure <code>OPENAI_API_KEY</code> or <code>ANTHROPIC_API_KEY</code> in the backend environment to request AI recommendations.</p>}
            {proposal.provider && <Text className="assistant-muted">Recommendation provider: {proposal.provider === 'openai' ? 'OpenAI' : proposal.provider === 'claude' ? 'Claude' : proposal.provider}</Text>}
            {Object.keys(proposal.resolved_params).length ? <ParameterChanges changes={Object.fromEntries(Object.entries(proposal.resolved_params).map(([k,v]) => [k,{before:run.hyperparameters[k],after:v}]))}/>
              : <Text>{proposal.demo_mode ? 'No parameter changes are available until the AI provider is configured.' : 'No eligible parameter changes were proposed.'}</Text>}
            <h3>Reasoning</h3><Text>{proposal.reasoning}</Text><h3>Expected impact</h3><Text>{proposal.expected_impact}</Text>
            <Button className="assistant-submit" disabled={!!busy || !trust || !Object.keys(proposal.resolved_params).length} onClick={train}>Approve &amp; Run</Button>
            <Button size="sm" variant="outline" disabled={!!busy} onClick={() => setProposal(undefined)}>Dismiss recommendation</Button></>}
        </div>
      </section>
    </div>}
  </div>
}
