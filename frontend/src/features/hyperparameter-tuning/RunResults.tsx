import type { Changes, Comparison, Difference, Params, Row, Run } from './types'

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
  if (value === null) return 'None'
  return typeof value === 'object' ? JSON.stringify(value) : String(value)
}

function Table({labels,rows}: {labels:string[]; rows:string[][]}) {
  return <div className="tuning-scroll"><table><thead><tr>{labels.map(l=><th key={l}>{l}</th>)}</tr></thead>
    <tbody>{rows.map(([k,...cells],i)=><tr key={i}><th scope="row">{k}</th>{cells.map((c,j)=><td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
}
function parameterRows(params: Params, changes: boolean) {
  const groups: Record<string,string[][]> = Object.create(null)
  for (const [key,val] of Object.entries(params)) {
    if (!changes && (val === null || val === 'deprecated')) continue
    const parts=key.split('__')
    const name=parts.pop()!
    const group=parts.join(' / ') || 'Model or pipeline'
    const row=changes ? [name,setting((val as Changes).before),setting((val as Changes).after)] : [name,setting(val)]
    ;(groups[group] ??= []).push(row)
  }
  return Object.entries(groups).map(([group,rows])=><section key={group}><h4>{group}</h4>
    <Table labels={changes ? ['Parameter','Current','New'] : ['Parameter','Value']} rows={rows}/></section>)
}
export function Parameters({params}: {params:Params}) {return <>{parameterRows(params,false)}</>}
export function ParameterChanges({changes}: {changes:Record<string,Changes>}) {return <>{parameterRows(changes,true)}</>}

function PerformanceAssessment({run}: {run:Run}) {
  const benchmarks = Object.entries(run.benchmarks ?? {})
  const failed = benchmarks.filter(([, value]) => !value.passed)
  const validation = run.validation_metrics ?? {}
  const test = run.test_metrics ?? {}
  const objective = run.primary_metric
  const validationScore = validation[objective]
  const testScore = test[objective]
  const generalizationGap = Number.isFinite(validationScore) && Number.isFinite(testScore)
    ? Math.abs(validationScore - testScore) : undefined

  return <section className="tuning-assessment" aria-label="Model performance assessment">
    <h3>Performance assessment</h3>
    {benchmarks.length ? <>
      <p><strong>{failed.length ? 'Needs improvement' : 'Meets configured benchmarks'}.</strong>{' '}
        {failed.length ? `${failed.length} of ${benchmarks.length} test benchmark${benchmarks.length === 1 ? '' : 's'} missed the target.` : `All ${benchmarks.length} configured test benchmark${benchmarks.length === 1 ? '' : 's'} passed.`}</p>
      {failed.length > 0 && <ul>{failed.map(([name, value]) => <li key={name}>
        {label(name)} scored {score(value.actual)} against the target {score(value.threshold)}.
      </li>)}</ul>}
    </> : <p><strong>Measured; no pass/fail target was set.</strong> Scores are real holdout measurements, but there is no universal “good” score across datasets and tasks. Add test thresholds above before running to define success for this project.</p>}
    {generalizationGap !== undefined && <p>{generalizationGap > 0.1
      ? `The ${label(objective)} validation and test scores differ by ${generalizationGap.toFixed(3)}. Treat this as a possible generalization gap; compare more runs and inspect the split and data before choosing the model.`
      : `Validation and test ${label(objective).toLowerCase()} are within ${generalizationGap.toFixed(3)} of each other.`}</p>}
    <h4>Next steps</h4>
    <ul>
      {failed.length > 0
        ? <li>Request an AI hyperparameter proposal to explore changes aimed at the missed test targets. Review the proposal before approving another run.</li>
        : <li>Compare this run with other configurations in Experiment History; use the same dataset and evaluation setup when comparing scores.</li>}
      {generalizationGap !== undefined && generalizationGap > 0.1 && <li>Check for overfitting or a high-variance split before relying on this test score.</li>}
      {!benchmarks.length && <li>Set minimum accuracy or F1 thresholds in Model Configuration on your next run if your project has acceptance criteria.</li>}
    </ul>
    <p className="assistant-muted">These observations summarize measured results; they do not guarantee performance on future data.</p>
  </section>
}

const relative = (outcome:string) => ({Improved:'Above historical best',Regressed:'Below historical best',Unchanged:'Matches historical best',Mixed:'Mixed relative to historical best'} as Record<string,string>)[outcome] ?? outcome
function Delta({title,diff,historical=false}: {title:string;diff:Difference;historical?:boolean}) {
  const outcome=(v:string)=>historical?relative(v):v
  return <section><h3>{title} &middot; {outcome(diff.classification)}</h3>
    <Table labels={['Metric','Before','Selected','Difference','Outcome']} rows={Object.entries(diff.metrics).map(([k,v])=>[label(k),score(v.before),score(v.after),score(v.delta),outcome(v.outcome)])}/></section>
}
export function RunResults({run,comparison,open}: {run:Run;comparison?:Comparison;open:(id:string)=>void}) {
  const metric = comparison?.comparison_metric ?? run.primary_metric
  const roles = new Map<string, string[]>()
  if (comparison?.parent_run_id) {
    const relationships: [string, string | null][] = [
      ['Selected Run', run.run_id],
      ['Starting Run', comparison.baseline_run_id],
      ['Parent Run', comparison.parent_run_id],
      ['Previous Best', comparison.previous_best_run_id],
      ['Best After This Run', comparison.best_run_id],
    ]
    for (const [role, id] of relationships) {
      if (id) roles.set(id, [...(roles.get(id) ?? []), role])
    }
  }
  const parentIsPreviousBest = comparison?.parent_run_id &&
    comparison.parent_run_id === comparison.previous_best_run_id && comparison.comparison
  return <div className="tuning-results">
    <header>
      <h3>{label(run.source)} &middot; {short(run.run_id)}</h3>
      <p>{modelName(run.model_name)} &middot; {run.duration_seconds.toFixed(3)} s</p>
      <p>Dataset: {datasetName(run)}{run.dataset && <> ({run.dataset.source})</>}</p>
      <p>Optimization objective: {label(run.primary_metric)}</p>
      {metric !== run.primary_metric && <p>Comparison metric: {label(metric)}</p>}
    </header>
    <section><h3>Evaluation results</h3>
      <Table labels={['Metric','Validation','Test']} rows={Object.entries(run.validation_metrics).map(([k,v])=>[label(k),score(v),score(run.test_metrics[k])])}/>
      {Object.keys(run.benchmarks).length>0 && <Table labels={['Test benchmark','Threshold','Actual','Result']} rows={Object.entries(run.benchmarks).map(([k,v])=>[label(k),score(v.threshold),score(v.actual),v.passed?'Passed':'Failed'])}/>}
    </section>
    <PerformanceAssessment run={run}/>
    {comparison?.comparison && <section>
      <Delta title={parentIsPreviousBest ? 'Parent Run Validation (also Previous Best)' : 'Parent Run Validation'} diff={comparison.comparison.validation_metrics}/>
      <details><summary>Parent Run Test Comparison</summary><Delta title="Parent Run Test" diff={comparison.comparison.test_metrics}/></details>
    </section>}
    {comparison?.previous_best_validation && !parentIsPreviousBest &&
      <Delta title="Previous Best Validation" diff={comparison.previous_best_validation} historical/>}
    {roles.size > 0 && <section>
      <h3>Experiment lineage</h3>
      <ul className="tuning-lineage">
        {[...roles].map(([id,items])=><li key={id} data-selected={id === run.run_id}>
          <div className="tuning-lineage-roles">{items.map(role=><span key={role}>{role}</span>)}</div>
          <div>{id === run.run_id ? <span title={id}>{short(id)}</span> :
            <button className="run-link" title={id} onClick={()=>open(id)}>{short(id)}</button>}
            {' / '}{label(metric)} {score(comparison?.lineage_scores?.[id] ?? (id === run.run_id ? run.validation_metrics[metric] : null))}</div>
        </li>)}
      </ul>
    </section>}
  </div>
}
