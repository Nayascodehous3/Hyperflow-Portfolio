import { useState } from 'react'
import { datasetName, label, modelName, score, short } from './RunResults'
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
    <div className="tuning-scroll"><table><thead><tr>{['Run','Model / dataset','Date','Type','Objective','Validation score','Duration','Best in scope'].map(t=><th key={t}>{t}</th>)}</tr></thead>
    <tbody>{filtered.map(r=>{const rank=metric||r.primary_metric
      return <tr key={r.run_id} className={selected===r.run_id?'selected-run':''}><td><button className="run-link" aria-current={selected===r.run_id} title={r.run_id} onClick={()=>open(r.run_id, metric || undefined)}>{short(r.run_id)}</button></td>
        <td>{modelName(r.model_name)}<br/>{datasetName(r)}</td><td>{new Date(r.timestamp).toLocaleString()}</td><td>{label(r.source)}</td><td>{label(r.primary_metric)}</td>
        <td>{label(rank)} {score(r.validation_metrics[rank])}</td><td>{r.duration_seconds.toFixed(3)} s</td><td>{(r.best_metrics?.includes(rank) ?? r.is_best) ? 'Best '+label(rank) : ''}</td></tr>})}</tbody></table>
        {!filtered.length && <p>No matching runs.</p>}</div></>
}
