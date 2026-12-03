import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { HowItWorks } from '@/components/HowItWorks'
import { DatasetSplitEditor, parseSplit } from './DatasetSplit'
import type { SplitDraft } from './DatasetSplit'
import { InlineNotice, PageHeader } from '@/components/ui'
import contractTemplate from '../../../../demo_fixtures/model_contract_template.py?raw'
import { Button, Heading, Stack, Text, Textarea } from '@chakra-ui/react'
import { DisplayChip } from './DisplayChip'
import { encodeCSV, getSuite, matchSuite, retest } from '../automated-testing/api'
import type { SavedSuite, Upload } from '../automated-testing/api'
import { HistoryTable } from './HistoryTable'
import { api } from './api'
import { label, modelName, short, Parameters, ParameterChanges, RunResults } from './RunResults'
import type { Analysis, Comparison, Model, Proposal, Row, Run, Summary } from './types'
import './tuning.css'

const normalizeSource = (value: string) => value.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')

function canRecommend(run: Run) {
  return Number.isFinite(run.validation_metrics[run.primary_metric])
}

export type TuningHandoff = { resumeRunId: string } | { benchmarkSuiteId: string }

export default function HyperparameterTuningPage({source, setSource, handoff, consumeHandoff}: {
  source: string; setSource: (source: string) => void; handoff?: TuningHandoff; consumeHandoff: () => void
}) {
  const detailsPanel = useRef<HTMLElement>(null)
  const handledResume = useRef<TuningHandoff>(undefined)
  const [tab, setTab] = useState<'tune'|'history'>('tune')
  const [csv,setCsv] = useState<Upload>()
  const [splitDraft, setSplitDraft] = useState<SplitDraft>()
  const [suite,setSuite] = useState<SavedSuite>()
  const [analysis, setAnalysis] = useState<Analysis>()
  const [modelId, setModelId] = useState('')
  const [metric, setMetric] = useState('')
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
  const splitOverride = parseSplit(splitDraft)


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
  function changeSplit(value?: SplitDraft) {
    setSplitDraft(value)
  }
  function edit(value: string) {
    changeSplit()
    setSource(normalizeSource(value))
    setSuite(undefined); setAnalysis(undefined); setModelId(''); setMetric(''); setError(''); resetRun()
  }
  function select(model?: Model) {
    changeSplit()
    setSuite(undefined)
    setModelId(model?.id ?? '')
    setMetric(Object.keys(model?.metrics ?? {})[0] ?? '')
    resetRun()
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
      else {
        const model = report.models.find(m => m.mode !== 'inspect') ?? report.models[0]
        await selectWithBenchmark(model)
      }
    })
  }
  async function selectWithBenchmark(model?: Model) {
    select(model)
    if (model && model.mode !== 'inspect') {
      setSuite((await matchSuite({source, model_id: model.id, upload: csv})) ?? undefined)
    }
  }

  function retestRun(record: Run) {
    void perform('Running validation benchmarks', async () => {
      const benchmark = await retest(record.run_id)
      if (run?.run_id === record.run_id) {
        setRun({...run, benchmark})
        setSummary(current => current && {...current, benchmark})
      }
      if (detail?.run_id === record.run_id) setDetail({...detail, benchmark})
      if (tab === 'history') setHistory((await api.history()).reverse())
    })
  }

  function train() {
    if (!analysis || !selected || !trust || (run && !proposal)) return
    if (!run && splitDraft && !splitOverride) return
    if (selected.mode === 'contract' && analysis.contract_execution_enabled === false) return
    const body = {source, model_id: selected.id, source_digest: analysis.source_digest, metric,
      approved: true as const, trust_contract: selected.mode === 'contract'}
    void perform(run ? 'Running approved changes' : 'Running model', async () => {
      const result = run && proposal ? await api.rerun(run.run_id, proposal.proposal_id, body)
        : await api.baseline({...body, upload: csv, benchmark_suite_id: suite?.id, split_override: splitOverride})
      setProposal(undefined); setSummary(result)
      setRun(undefined)
      try {
        const record = await api.detail(result.run_id)
        setRun(result.benchmark?.notice || (result.benchmark?.error && record.benchmark?.status === 'Not Tested')
          ? {...record, benchmark: result.benchmark} : record)
      }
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
    const message = id ? 'Delete run '+short(id)+'? Runs that depend on it must be deleted first.' : 'Permanently clear all runs and proposals? Benchmark suites and their CSVs will be kept.'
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
  async function restoreRun(record: Run) {
    const storedSource = record.script_source
    const existing = analysis?.source_digest === record.source_digest ? analysis : undefined
    if (!existing && source.trim() && source !== storedSource
        && !window.confirm('Replace the Python code currently in the editor with the script for this run?')) return

    if (existing || storedSource) {
      const report = existing ?? await api.analyze(storedSource!)
      const model = resumeModel(record, report)
      const cmp = detail?.run_id === record.run_id && comparison?.comparison_metric === record.primary_metric
        ? comparison : await api.compare(record.run_id)
      if (!existing) setSource(storedSource!)
      setAnalysis(report)
      attach(record, model, cmp)
      return
    }
    setCsv(undefined); setCsvInputKey(k => k + 1)
    setTab('tune')
    edit(''); setResume(record)
  }

  const resumeFromTesting = useEffectEvent((id: string) => {
    void perform('Restoring run', async () => restoreRun(await api.detail(id)))
  })
  const restoreBenchmark = useEffectEvent((id: string) => {
    void perform('Restoring benchmark suite', async () => {
      const saved = await getSuite(id)
      if (source.trim() && source !== saved.source
          && !window.confirm('Replace the Python code currently in the editor with the script for this suite?')) return
      const report = await api.analyze(saved.source)
      const model = report.models.find(item => item.id === saved.model_id && item.mode !== 'inspect')
      if (!model || report.source_digest !== saved.source_digest) throw new Error('The saved model could not be identified.')
      setSource(saved.source); setAnalysis(report); select(model)
      setResume(undefined); setCsv(saved.upload ?? undefined); setCsvInputKey(k => k + 1)
      setSuite(saved); setTab('tune')
    })
  })
  useEffect(() => {
    if (!handoff || handledResume.current === handoff) return
    handledResume.current = handoff
    if ('resumeRunId' in handoff) resumeFromTesting(handoff.resumeRunId)
    else restoreBenchmark(handoff.benchmarkSuiteId)
    consumeHandoff()
  }, [handoff, consumeHandoff])
  const detailId = detail?.run_id
  useEffect(() => {
    if (tab === 'history' && detailId) detailsPanel.current?.scrollIntoView?.({block: 'nearest'})
  }, [tab, detailId])

  return <div className="tuning-page">
    <PageHeader title="Hyperparameter Tuning" description="Evaluate your Python model and compare approved hyperparameter changes."/>
    <HowItWorks><p>HyperFlow analyzes Python scripts to detect supported models, datasets, hyperparameters, and evaluation settings. For supported scikit-learn recipes, it reconstructs the estimator or pipeline and applies approved parameter changes. AI recommendations use validation scores from comparable prior runs with matching evaluation partitions. Training fits the model for validation; a fresh fit on training and validation rows is scored on the separate test set. Use the custom model contract example for unsupported models, dynamic Python, or custom data and training workflows. The contract supplies its own loading, splitting, training, and scoring logic. Run only scripts you trust.</p></HowItWorks>
    <div className="model-tabs" role="group" aria-label="Tuning view">
      <Button size="sm" disabled={!!busy} aria-pressed={tab==='tune'} onClick={() => {setTab('tune'); setError('')}}>Tune Model</Button>
      <Button size="sm" disabled={!!busy} aria-pressed={tab==='history'} onClick={historyTab}>Experiment History</Button>
    </div>
    {busy && <p role="status">{busy}...</p>}
    {error && <InlineNotice tone="error">{error}</InlineNotice>}
    {tab === 'history' ? <div className="history-layout">
      <section className="panel model-panel history-panel">
        <div className="run-summary-title">
          <Heading as="h2" size="md">Saved runs</Heading>
          {history.length > 0 && <Button size="xs" variant="outline" className="model-secondary model-destructive"
            disabled={!!busy} onClick={() => remove()}>Clear all history</Button>}
        </div>
        {!history.length && !busy && !error && <Text>No saved runs yet.</Text>}
        {history.length > 0 && <fieldset disabled={!!busy}>
          <HistoryTable rows={history} selected={detail?.run_id} open={openRun}/>
        </fieldset>}
      </section>
      {detail && <section ref={detailsPanel} className="panel model-panel history-panel history-detail">
        <Heading as="h2" size="md">Run details</Heading>
        <RunResults run={detail} comparison={comparison} open={openRun} busy={!!busy} onRetest={() => retestRun(detail)}/>
        <div className="model-actions">
          {canRecommend(detail) ? <Button className="model-primary" disabled={!!busy}
            onClick={() => void perform('Restoring run', () => restoreRun(detail))}>Continue Optimizing</Button>
            : <Text>AI recommendations require a measured score for the selected validation objective.</Text>}
          <Button size="sm" variant="outline" className="model-secondary model-destructive" disabled={!!busy}
            onClick={() => remove(detail.run_id)}>Delete Run</Button>
        </div>
      </section>}
    </div> : <div className="model-tune-grid">
      <section className="panel model-panel"><Heading as="h2" size="md">Model Configuration</Heading>
        <fieldset disabled={!!busy}><Stack gap="3" mt="3">
          {resume && <div><p>Load the original script for {short(resume.run_id)} to continue.</p>
            <Button size="xs" variant="outline" className="model-secondary" onClick={() => {setResume(undefined); setError('')}}>Cancel resume</Button></div>}
          <label htmlFor="tuning-code">Python code</label>
          <Textarea id="tuning-code" className="model-code" rows={8} value={source} onChange={e => edit(e.target.value)} placeholder="Paste your Python training script"/>
          <div className="model-actions">
            <Button size="xs" variant="outline" className="model-secondary" onClick={() => {
              if (source.trim() && !window.confirm('Replace the Python code currently in the editor with the runnable contract example?')) return
              edit(contractTemplate)
            }}>Load runnable contract example</Button>
          </div>
          <div className="model-uploads">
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
          <label>Optional CSV (Up to 2 MiB)<input key={csvInputKey} type="file" accept=".csv" disabled={!!run || !!resume} onChange={e=>{
            const file=e.target.files?.[0]
            e.target.value = ''
            void perform('Reading CSV', async () => {
              setCsv(undefined); edit(source)
              if (file) setCsv(await encodeCSV(file))
            })
          }}/></label>
          </div>
          {run?.dataset?.source === 'upload' && <Text>Using saved CSV: {run.dataset.name}</Text>}
          {csv && !run && <><Text>Using CSV: {csv.filename}</Text>
            <Button size="xs" variant="outline" className="model-secondary" onClick={() => {setCsv(undefined); edit(source)}}>Remove CSV</Button></>}
          {suite && !run && <p className="run-meta"><DisplayChip tone="blue">Benchmark suite: {suite.name} (revision {suite.revision})</DisplayChip></p>}
          <Button className="model-primary" disabled={!source.trim()} onClick={analyze}>Analyze Script</Button>
          {analysis && <div className="model-detection">
            <div className="run-meta">{analysis.frameworks.map(framework => <DisplayChip key={framework}>{framework}</DisplayChip>)}
              {!analysis.models.length && <Text>No supported model detected.</Text>}</div>
            {analysis.models.length > 0 && <label>Detected model<select disabled={!!resume} value={modelId} onChange={e => {
              const model = analysis.models.find(m => m.id === e.target.value)
              void perform('Checking benchmark suite', () => selectWithBenchmark(model))
            }}>
              {analysis.models.map(m => <option key={m.id} value={m.id}>{modelName(m.label)}{analysis.models.filter(item => item.label === m.label).length > 1 && m.line && ` (line ${m.line})`}</option>)}</select></label>}
            {!run && selected?.params && <details className="run-disclosure"><summary>Detected hyperparameters</summary>
              <Parameters params={selected.params} model={selected}/>
            </details>}
            {selected?.reason && <Text>{selected.reason}</Text>}
            {selected?.mode === 'contract' && <InlineNotice>
              Custom execution uses the script's prepare_data, create_model, train, and evaluate functions.
              {analysis.contract_execution_enabled === false &&
                <> <strong>Run Model is disabled on this backend.</strong> Restart FastAPI with <code>HYPERFLOW_TRUST_LOCAL_CONTRACTS=1</code> to allow trusted local scripts. The script runs with the backend user's permissions; the worker timeout is not a security sandbox.</>}
            </InlineNotice>}
            {analysis.frameworks.some(name => ['torch', 'xgboost', 'tensorflow'].includes(name)) &&
              <Text className="model-muted">See <code>backend/requirements-ml-extras.txt</code> for optional model dependencies. TensorFlow is installed separately.</Text>}
            {analysis.unresolved.map(reason => <Text key={reason}>{reason}</Text>)}
            {selected && selected.mode !== 'inspect' && <>
              <label>Optimization metric<select value={metric} disabled={!!run || !!resume} onChange={e => setMetric(e.target.value)}>
                {Object.keys(selected.metrics ?? {}).map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>

              {!run && !resume && <DatasetSplitEditor model={selected} draft={splitDraft} onChange={changeSplit}/>}
              <label className="model-trust"><input type="checkbox" checked={trust} onChange={e => setTrust(e.target.checked)}/> I trust this script and approve local execution.</label>
              {!run && <Button className="model-primary" disabled={!trust || !metric || !!resume || (!!splitDraft && !splitOverride) || (selected.mode === 'contract' && analysis.contract_execution_enabled === false)} onClick={train}>Run Model</Button>}
            </>}
          </div>}
        </Stack></fieldset>
      </section>
      <section className="panel model-panel"><Heading as="h2" size="md">Results</Heading>
        <div className="model-results" aria-busy={!!busy}>
          {!run && <Text className="model-muted">Analyze a trusted script and run the model to see measured results.</Text>}
          {run && <><RunResults run={run} comparison={summary} open={openRun} busy={!!busy} onRetest={() => retestRun(run)}/>
            {!proposal && (canRecommend(run) ? <Button className="model-primary" disabled={!!busy} onClick={() => void perform('Requesting recommendations', async () => setProposal(await api.recommend(run.run_id)))}>
              {run.source !== 'BASELINE' ? 'Continue Optimizing' : 'Get AI Recommendations'}</Button>
              : <Text>AI recommendations require a measured score for the selected validation objective.</Text>)}
          </>}
                {proposal && run && <><h3>Proposed changes</h3>
            {proposal.demo_mode && <InlineNotice>AI provider unavailable. Configure an API key on the backend to receive measured-run-specific recommendations.</InlineNotice>}
            {proposal.provider && <Text className="model-muted">Recommendation provider: {proposal.provider}</Text>}
            {proposal.policy_context && <InlineNotice>
              Adaptive feedback: epsilon-greedy {proposal.policy_context.strategy} on {label(proposal.policy_context.objective)} validation scores
              {' '}({Math.round(proposal.policy_context.epsilon * 100)}% exploration rate; holdout scores are excluded).
              {proposal.policy_context.selected_action && <> Historical action {proposal.policy_context.selected_action.latest_run_code} averaged {proposal.policy_context.selected_action.mean_validation_reward.toFixed(4)} validation reward across {proposal.policy_context.selected_action.observations} run(s).</>}
              {proposal.policy_context.strategy === 'cold_start' && <> No comparable tuning history exists yet; this first measured run will seed the feedback loop.</>}
            </InlineNotice>}
            {Object.keys(proposal.resolved_params).length ? <ParameterChanges proposed changes={Object.fromEntries(Object.entries(proposal.resolved_params).map(([k,v]) => [k,{before:run.hyperparameters[k],after:v}]))}/>
              : <Text>No eligible parameter changes were proposed.</Text>}
            <h3>Reasoning</h3><Text>{proposal.reasoning}</Text><h3>Expected impact</h3><Text>{proposal.expected_impact}</Text>
            <Button className="model-primary" disabled={!!busy || !trust || !Object.keys(proposal.resolved_params).length} onClick={train}>Approve &amp; Run</Button>
            <Button size="sm" variant="outline" className="model-secondary" disabled={!!busy} onClick={() => setProposal(undefined)}>Dismiss recommendation</Button></>}
        </div>
      </section>
    </div>}
  </div>
}
