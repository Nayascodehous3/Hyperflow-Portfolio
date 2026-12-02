import { useState } from 'react'
import { datasetName, label, modelName, score, short } from './RunResults'
import { BenchmarkChip, DisplayChip } from './DisplayChip'
import type { Row } from './types'

const runType = (source: string) => source === 'MANUAL' ? 'BASELINE' : source

export function HistoryTable({rows,selected,open}: {rows:Row[];selected?:string;open:(id:string, metric?: string)=>void}) {
  const [model,setModel]=useState(''),[dataset,setDataset]=useState(''),[type,setType]=useState(''),[metric,setMetric]=useState('')
  const datasetKey=(r:Row)=>r.dataset_id ?? r.dataset?.id ?? 'unknown'
  const datasets = new Map<string, string>()
  for (const row of rows) {
    const key = datasetKey(row)
    const name = datasetName(row) + (row.dataset ? ' (' + row.dataset.source + ')' : '')
    if (datasets.has(key)) continue
    let description = name
    let duplicate = 2
    while ([...datasets.values()].includes(description)) description = name + ' #' + duplicate++
    datasets.set(key, description)
  }
  const options=(values:string[],display:(v:string)=>string)=>
    [...new Set(values)].sort().map(v=><option key={v} value={v}>{display(v)}</option>)
  const filtered=rows.filter(r=>(!model||r.model_name===model)&&(!dataset||datasetKey(r)===dataset)&&(!type||runType(r.source)===type)&&(!metric||metric in r.validation_metrics))
  if (metric) filtered.sort((a,b) => {
    const group = (a.comparison_scope ?? a.scope ?? a.run_id).localeCompare(b.comparison_scope ?? b.scope ?? b.run_id)
    if (group) return group
    const delta = a.validation_metrics[metric] - b.validation_metrics[metric]
    return (a.directions?.[metric] === 'min' ? delta : -delta) || a.timestamp.localeCompare(b.timestamp)
  })
  return <><div className="tuning-filters">
    <label>Model<select value={model} onChange={e=>setModel(e.target.value)}><option value="">All models</option>{options(rows.map(r=>r.model_name),modelName)}</select></label>
    <label>Dataset<select value={dataset} onChange={e=>setDataset(e.target.value)}><option value="">All datasets</option>{options([...datasets.keys()], id => datasets.get(id)!)}</select></label>
    <label>Type<select value={type} onChange={e=>setType(e.target.value)}><option value="">All types</option>{options(rows.map(r=>runType(r.source)),label)}</select></label>
    <label>Rank by<select value={metric} onChange={e=>setMetric(e.target.value)}><option value="">Original objective</option>{options(rows.flatMap(r=>Object.keys(r.validation_metrics)),label)}</select></label></div>
    <div className="tuning-scroll run-table-frame" tabIndex={0} role="region" aria-label="Saved runs table">
      <table className="history-table">
        <thead><tr>{['Run', 'Model / dataset', 'Date', 'Type', 'Objective', 'Validation score', 'Duration',
          'Benchmark', 'Best in scope'].map(title => <th scope="col" key={title}>{title}</th>)}</tr></thead>
        <tbody>{filtered.map(row => {
          const rank = metric || row.primary_metric
          const isBest = row.best_metrics?.includes(rank) ?? row.is_best
          const date = new Date(row.timestamp)
          return <tr key={row.run_id} className={selected === row.run_id ? 'selected-run' : ''}>
            <th scope="row"><button className="run-link" aria-current={selected === row.run_id || undefined}
              title={row.run_id} onClick={() => open(row.run_id, metric || undefined)}>{short(row.run_id)}</button></th>
            <td><strong title={row.model_name}>{modelName(row.model_name)}</strong>
              <small>{datasetName(row)}</small></td>
            <td><time dateTime={row.timestamp}>{date.toLocaleDateString()}<small>{date.toLocaleTimeString()}</small></time></td>
            <td><DisplayChip tone={row.source === 'AI_RERUN' ? 'blue' : 'neutral'}>{label(row.source)}</DisplayChip></td>
            <td><DisplayChip>{label(row.primary_metric)}</DisplayChip></td>
            <td><DisplayChip title={label(rank)}>{metric && label(rank) + ' '}{score(row.validation_metrics[rank])}</DisplayChip></td>
            <td><span className="run-duration">{row.duration_seconds.toFixed(3)} s</span></td>
            <td><BenchmarkChip status={row.benchmark?.status}
              count={row.benchmark?.total !== undefined ? `${row.benchmark.passed}/${row.benchmark.total}` : undefined}/></td>
            <td>{isBest ? <DisplayChip tone="blue">Best {label(rank)}</DisplayChip> : <span className="run-note">&#8212;</span>}</td>
          </tr>
        })}</tbody>
      </table>
      {!filtered.length && <p className="history-empty">No matching runs.</p>}
    </div>
  </>
}
