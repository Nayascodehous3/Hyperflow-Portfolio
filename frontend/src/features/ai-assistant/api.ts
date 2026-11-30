import type {
  CodeSuggestionRequest,
  CodeSuggestionResponse,
  ErrorExplainRequest,
  ErrorExplainResponse,
} from './types'

export interface AiAssistantApi {
  suggestCode(request: CodeSuggestionRequest): Promise<CodeSuggestionResponse>
  explainError(request: ErrorExplainRequest): Promise<ErrorExplainResponse>
}

interface HttpOptions {
  baseUrl: string
  getAccessToken: () => Promise<string>
  fetchRequest?: typeof fetch
}

export function createHttpAiAssistantApi({
  baseUrl,
  getAccessToken,
  fetchRequest = fetch,
}: HttpOptions): AiAssistantApi {
  const origin = new URL(baseUrl)
  if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password) {
    throw new Error('Configure an HTTP or HTTPS HyperFlow API URL.')
  }

  async function post<ResponseBody>(path: string, request: object): Promise<ResponseBody> {
    const token = await getAccessToken()
    if (!token.trim()) throw new Error('Sign in before using the AI Assistant.')

    const response = await fetchRequest(new URL(path, origin), {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      redirect: 'error',
    })

    if (response.status === 401) throw new Error('Your session has expired. Sign in and try again.')
    if (response.status === 403) throw new Error('You do not have permission to use the AI Assistant.')
    if (response.status === 422) throw new Error('Check the submitted fields and try again.')
    if (!response.ok) throw new Error('The AI Assistant is unavailable. Try again.')
    return response.json()
  }

  return {
    suggestCode: request => post('/ai/suggest-code', request),
    explainError: request => post('/ai/explain-error', request),
  }
}
