import { SplitSummary } from './DatasetSplit'
import type { ReactNode } from 'react'
import { parameterOrigins } from './parameterOrigins'
import { Button } from '@chakra-ui/react'
import { BenchmarkChip, DisplayChip } from './DisplayChip'
import type { Changes, Comparison, Difference, Model, Params, Row, Run } from './types'

export function label(key: string) {
  const names: Record<string,string> = {f1_score:'F1',roc_auc:'ROC AUC',r2_score:'R-squared',BASELINE:'Manual Run',AI_RERUN:'AI Rerun',MANUAL:'Manual Run'}
  const words = key.replace(/_score$/, '').replaceAll('_',' ')
  return names[key] ?? words.charAt(0).toUpperCase()+words.slice(1)
}
export const modelName = (name: string) => name.split('.').at(-1) ?? name
export const short = (id: string) => id.slice(0,8)
export const datasetName = (r: Pick<Row,'dataset'>) => r.dataset?.name ?? 'Unidentified (legacy)'
export const score = (n?: number | null) => n == null ? 'Unavailable' : n.toFixed(4)
function setting(value: unknown) {
  if (value === undefined) return 'Unavailable'
  if (value === null) return 'None'
  return typeof value === 'object' ? JSON.stringify(value) : String(value)
}

function Table({labels,rows}: {labels:string[]; rows:ReactNode[][]}) {
  return <div className="tuning-scroll"><table><thead><tr>{labels.map(l=><th key={l}>{l}</th>)}</tr></thead>
    <tbody>{rows.map(([k,...cells],i)=><tr key={i}><th scope="row">{k}</th>{cells.map((c,j)=><td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
}
function parameterRows(params: Params, changes = false, proposed = false) {
  const groups = new Map<string, ReactNode[][]>()
  for (const [key, value] of Object.entries(params)) {
    const parts = key.split('__')
    const name = parts.pop()!.replaceAll('_', ' ')
    const group = parts.join(' / ') || 'Model or pipeline'
    const identifier = <><strong>{name}</strong><small className="parameter-identifier"><code>{key}</code></small></>
    const row = changes ? [identifier, setting((value as Changes).before), setting((value as Changes).after)]
      : [identifier, setting(value)]
    groups.set(group, [...(groups.get(group) ?? []), row])
  }
  return [...groups].map(([group, rows]) => <section key={group}><h4>{group}</h4>
    <Table labels={changes ? ['Parameter', proposed ? 'Current' : 'Previous', proposed ? 'Proposed' : 'Current'] : ['Parameter', 'Value']} rows={rows}/></section>)
}

export function ParameterChanges({changes, proposed = false}: {changes: Record<string, Changes>; proposed?: boolean}) {
  return <>{parameterRows(changes, true, proposed)}</>
}

export function Parameters({params, model, run, comparison}: {
  params: Params; model?: Model; run?: Run; comparison?: Comparison
}) {
  const { aiApplied, otherChanges, inherited, declared, additional, unapplied, knownSource } =
    parameterOrigins(params, model, run, comparison?.parameter_changes)
  const has = (values: Params) => Object.keys(values).length > 0
  return <div className="parameter-groups">
    {has(aiApplied) && <section><h4>AI recommendations applied in this run</h4><ParameterChanges changes={aiApplied}/></section>}
    {has(otherChanges) && <section><h4>Other changes from parent</h4><ParameterChanges changes={otherChanges}/></section>}
    {has(unapplied) && <details className="run-disclosure">
      <summary>Recommendations not applied as proposed</summary>{parameterRows(unapplied)}
    </details>}
    {run?.source === 'AI_RERUN' && !has(aiApplied) && <p className="run-note">
      {run.ai_response?.applied_params ? 'No matching AI changes are recorded for this run.' : 'AI change details are unavailable for this run.'}
    </p>}
    {has(declared) && <section><h4>Declared in Python script</h4>{parameterRows(declared)}</section>}
    {has(inherited) && <details className="run-disclosure"><summary>Inherited overrides</summary>{parameterRows(inherited)}</details>}
    {has(additional) && <details className="run-disclosure">
      <summary>{knownSource ? 'Additional model parameters' : 'Parameters with unspecified origin'}</summary>{parameterRows(additional)}
    </details>}
    {!has(params) && <p className="run-note">No saved parameters.</p>}
  </div>
}

const relative = (outcome: string) => ({
  Improved: 'Above historical best', Regressed: 'Below historical best',
  Unchanged: 'Matches historical best', Mixed: 'Mixed relative to historical best',
} as Record<string, string>)[outcome] ?? outcome

const outcomeText = (outcome: string) => outcome === 'Regressed' ? 'Worsened' : outcome
const metricValue = (value?: number | null) => value == null ? '—' : score(value)

function Delta({title, diff, historical = false}: {title: string; diff: Difference; historical?: boolean}) {
  const outcome = historical ? relative : outcomeText
  return <details className="run-disclosure">
    <summary>{title} <DisplayChip>{outcome(diff.classification)}</DisplayChip></summary>
    <Table labels={['Metric', 'Before', 'Selected', 'Difference', 'Outcome']}
      rows={Object.entries(diff.metrics).map(([key, value]) => [label(key), score(value.before), score(value.after),
        score(value.delta), outcome(value.outcome)])}/>
  </details>
}

export function RunResults({run, comparison, open, onRetest, busy}: {
  run: Run; comparison?: Comparison; open: (id: string) => void; onRetest: () => void; busy: boolean
}) {
  const metric = comparison?.comparison_metric ?? run.primary_metric
  const parent = comparison?.comparison
  const parentIsPreviousBest = parent && comparison?.parent_run_id === comparison?.previous_best_run_id
  const roles = new Map<string, string[]>()
  if (comparison) {
    const relationships: [string, string | null][] = [
      ['Selected Run', run.run_id],
      ['Starting Run', comparison.baseline_run_id],
      ['Parent Run', comparison.parent_run_id],
      ['Previous Best', comparison.previous_best_run_id],
      ['Current Best', comparison.best_run_id],
    ]
    for (const [role, id] of relationships) {
      if (id) roles.set(id, [...(roles.get(id) ?? []), role])
    }
  }
  const benchmark = run.benchmark
  const checks = new Map(benchmark?.cases?.map(check => [check.metric, check]))
  const metrics = new Set([...Object.keys(run.validation_metrics), ...Object.keys(run.test_metrics),
    ...Object.keys(parent?.validation_metrics.metrics ?? {}), ...checks.keys()])
  const evaluated = benchmark?.evaluated_suite
  const suite = benchmark?.suite
  const outdated = benchmark?.status === 'Outdated'

  return <div className="tuning-results">
    <header className="run-summary">
      <div className="run-summary-title">
        <h3>{label(run.source)} <code title={run.run_id}>{short(run.run_id)}</code></h3>
        <BenchmarkChip status={benchmark?.status}
          count={benchmark?.total !== undefined ? `${benchmark.passed}/${benchmark.total}` : undefined}/>
      </div>
      <strong title={run.model_name}>{modelName(run.model_name)}</strong>
      <div className="run-meta">
        <DisplayChip>Dataset: {datasetName(run)}{run.dataset && ` (${run.dataset.source})`}</DisplayChip>
        <DisplayChip tone="blue">Objective: {label(run.primary_metric)}</DisplayChip>
        <DisplayChip>{run.duration_seconds.toFixed(3)} s</DisplayChip>
        {metric !== run.primary_metric && <DisplayChip>Comparison: {label(metric)}</DisplayChip>}
      </div>
    </header>

    {run.ai_response?.policy_context && <p className="run-note">
      Adaptive feedback used {run.ai_response.policy_context.algorithm.replaceAll('_', ' ')} ({run.ai_response.policy_context.strategy})
      on validation {label(run.ai_response.policy_context.objective)}. Its reward history excludes holdout scores.
    </p>}

    <section className="dataset-split" aria-label="Saved dataset split">
      <h3>Dataset Split</h3>
      {run.dataset_split?.source === 'script' && <p className="run-note">Script-defined split</p>}
      {run.dataset_split?.source === 'custom' && <p className="run-note">Custom percentages</p>}
      <SplitSummary split={run.dataset_split} saved/>
    </section>

    <details className="run-disclosure" key={run.run_id} open={run.source === 'AI_RERUN'}>
      <summary>Model configuration and hyperparameters</summary>
      <Parameters params={run.hyperparameters} model={run.validation_entry} run={run} comparison={comparison}/>
    </details>

    <section className="run-evaluation">
      <div className="run-summary-title">
        <h3>Evaluation and benchmarks</h3>
        {suite && <Button size="xs" variant="outline" className="model-secondary" disabled={busy}
          onClick={onRetest}>Retest saved validation scores</Button>}
      </div>
      {suite && <p className="run-note">{suite.name} · Revision {suite.revision}</p>}
      {outdated && evaluated && <p className="run-note run-note-warning">
        Displayed benchmark results are from {evaluated.name}, revision {evaluated.revision}.
      </p>}
      {benchmark?.notice && <p role="status" className="run-note">{benchmark.notice}</p>}
      {benchmark?.error && <p role="status" className="run-note">{benchmark.error}</p>}
      <div className="tuning-scroll run-table-frame" tabIndex={0} role="region" aria-label="Evaluation and benchmark scores">
        <table className="run-score-table">
          <thead><tr>{['Metric', 'Current Test Score', 'Current Validation Score', 'Parent Validation Score',
            'Difference', 'Outcome', 'Benchmark Target', 'Benchmark Status'].map(title => <th key={title} scope="col">{title}</th>)}</tr></thead>
          <tbody>{[...metrics].map(key => {
            const diff = parent?.validation_metrics.metrics[key]
            const check = checks.get(key)
            const tone = diff?.outcome === 'Improved' ? 'positive' : diff?.outcome === 'Regressed' ? 'negative' : 'neutral'
            const arrow = diff?.delta && diff.outcome !== 'Unchanged' ? (diff.delta > 0 ? '↑ ' : '↓ ') : ''
            const difference = diff ? `${arrow}${diff.delta > 0 ? '+' : ''}${score(diff.delta)}` : '—'
            return <tr key={key}>
              <th scope="row">{label(key)}</th>
              <td title={run.test_metrics[key]?.toString()}>{metricValue(run.test_metrics[key])}</td>
              <td title={run.validation_metrics[key]?.toString()}><strong>{metricValue(run.validation_metrics[key])}</strong></td>
              <td title={diff?.before.toString()}>{metricValue(diff?.before)}</td>
              <td>{diff ? <DisplayChip tone={tone} title={diff.delta.toString()}>{difference}</DisplayChip> : '—'}</td>
              <td>{diff ? <DisplayChip tone={tone}>{outcomeText(diff.outcome)}</DisplayChip> : '—'}</td>
              <td>{check ? <DisplayChip>{check.direction === 'max' ? '≥' : '≤'} {check.target}</DisplayChip> : '—'}</td>
              <td>{check ? <span className="run-benchmark-status" title={check.failure ?? undefined}>
                {outdated ? <DisplayChip tone="warning">{check.status === 'passed' ? 'Prior Pass' : 'Prior Fail'}</DisplayChip>
                  : <BenchmarkChip status={check.status === 'passed' ? 'Pass' : 'Fail'}/>}
              </span> : <BenchmarkChip/>}</td>
            </tr>
          })}</tbody>
        </table>
      </div>
    </section>

    {roles.size > 0 && <details className="run-disclosure">
      <summary>Experiment lineage</summary>
      <ul className="tuning-lineage">
        {[...roles].map(([id, items]) => <li key={id} data-selected={id === run.run_id}>
          <div className="tuning-lineage-roles">{items.map(role => <DisplayChip key={role}>{role}</DisplayChip>)}</div>
          <div>{id === run.run_id ? <code title={id}>{short(id)}</code> :
            <button className="run-link" title={id} onClick={() => open(id)}>{short(id)}</button>}
            {' · '}{label(metric)} {score(comparison?.lineage_scores?.[id] ?? (id === run.run_id ? run.validation_metrics[metric] : null))}</div>
        </li>)}
      </ul>
    </details>}
    {parent && <Delta title="Parent Run Test Comparison" diff={parent.test_metrics}/>}
    {parent && <details className="run-disclosure">
      <summary>Parent validation summary</summary>
      <p>{outcomeText(parent.validation_metrics.classification)}{parentIsPreviousBest && ' · Parent was also the previous best'}</p>
    </details>}
    {comparison?.previous_best_validation && !parentIsPreviousBest &&
      <Delta title="Previous Best Validation" diff={comparison.previous_best_validation} historical/>}
  </div>
}
