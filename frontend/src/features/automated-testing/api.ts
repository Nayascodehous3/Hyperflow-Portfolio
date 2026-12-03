import { authorizedFetch } from '../../demoAuth'

export interface Check {
  name: string
  metric: string
  direction: 'min' | 'max'
  target: number
}

type Result = Check & { actual: number; status: 'passed' | 'failed'; failure: string | null }

export interface Upload { filename: string; base64: string }
export interface Draft { source: string; model_id: string; upload?: Upload }
interface SuiteVersion { id: string; name: string; revision: number }
export interface SavedSuite extends SuiteVersion {
  scope: string | null
  model_name: string
  dataset: {name: string; source: string}
  directions: Record<string, 'min' | 'max'>
  benchmarks: Record<string, number>
}
export type SuiteInputs = SavedSuite & Draft & { source_digest: string }

export interface BenchmarkStatus {
  status: 'Pass' | 'Fail' | 'Not Tested' | 'Outdated' | 'Test Error'
  suite?: SuiteVersion
  evaluated_suite?: SuiteVersion
  passed?: number
  total?: number
  cases?: Result[]
  error?: string
  notice?: string
}

async function request<T>(action: string, method = 'GET', body?: unknown): Promise<T> {
  const base = import.meta.env.VITE_API_BASE_URL || window.location.origin
  let response: Response
  try {
    response = await authorizedFetch(new URL('/testing/' + action, base), {
      method, headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the testing backend. Check that FastAPI is running.')
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail)
      ? detail.map(item => item.msg).join('. ') : 'The testing request failed (HTTP ' + response.status + ').')
  }
  return response.json()
}

export const listSuites = () => request<SavedSuite[]>('suites')
export const getSuite = (id: string) => request<SuiteInputs>('suites/' + encodeURIComponent(id))
export const matchSuite = (draft: Draft) => request<SavedSuite | null>('suites/match', 'POST', draft)
export const previewDraft = (draft: Draft, benchmarks: Record<string, number>) =>
  request<{cases: Check[]; dataset: SavedSuite['dataset']}>('suites/preview', 'POST', {...draft, benchmarks})
export const createSuite = (draft: Draft, name: string, benchmarks: Record<string, number>) =>
  request<SavedSuite>('suites', 'POST', {...draft, name, benchmarks})
export const updateSuite = (id: string, name: string, benchmarks: Record<string, number>, revision: number) =>
  request<SavedSuite>('suites/' + encodeURIComponent(id), 'PUT', {name, benchmarks, revision})
export const deleteSuite = (id: string) => request('suites/' + encodeURIComponent(id), 'DELETE')
export const retest = (id: string) => request<BenchmarkStatus>('runs/' + encodeURIComponent(id) + '/retest', 'POST')

export async function encodeCSV(file: File): Promise<Upload> {
  if (!file.name.toLowerCase().endsWith('.csv') || !file.size || file.size > 2097152) {
    throw new Error('Choose a nonempty CSV up to 2 MiB.')
  }
  const bytes = new Uint8Array(await file.arrayBuffer())
  let binary = ''
  for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192))
  return {filename: file.name, base64: btoa(binary)}
}
