import type { SplitPercentages, Analysis, Comparison, Proposal, Row, Run, Summary } from './types'

const base = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001'
async function request<T>(path: string, body?: object, method = "POST"): Promise<T> {
  let response: Response
  try {
    response = await fetch(new URL('/model/' + path, base), body === undefined ? {method: method === 'DELETE' ? method : 'GET'} : {
      method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
  } catch {
    throw new Error('Cannot reach the model backend. Check that FastAPI is running at ' + base + '.')
  }
  if (!response.ok) {
    const message = (await response.json().catch(() => ({}))).detail
    throw new Error(typeof message === 'string' ? message : Array.isArray(message)
      ? message.map(err => err.msg).join('. ') : 'Model request failed (HTTP ' + response.status + ').')
  }
  return response.json()
}
type Execution = {split_override?: SplitPercentages; benchmark_suite_id?: string; upload?: {filename:string;base64:string}; source: string; model_id: string; source_digest: string; metric: string; approved: true; trust_contract: boolean}
const path = (id: string) => 'runs/' + encodeURIComponent(id)
export const api = {
  analyze: (source: string) => request<Analysis>('analyze', {source}),
  baseline: (body: Execution) => request<Summary>('runs', body),
  history: () => request<Row[]>('runs'),
  remove: (id?: string) => request((id ? path(id) : 'runs') + '?confirm=true', undefined, 'DELETE'),
  detail: (id: string) => request<Run>(path(id)),
  compare: (id: string, metric?: string) => request<Comparison>(
    path(id) + '/compare' + (metric ? '?metric=' + encodeURIComponent(metric) : '')),
  recommend: (id: string) => request<Proposal>(path(id) + '/recommend', {approved: true}),
  rerun: (id: string, proposal_id: string, body: Execution) =>
    request<Summary>(path(id) + '/rerun', {...body, proposal_id}),
}
