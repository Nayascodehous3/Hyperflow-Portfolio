export interface CodeSuggestionRequest {
  code_snippet: string
  context?: string | null
}

export interface CodeSuggestionResponse {
  suggested_code: string
  explanation: string
  improvements: string[]
}

export interface ErrorExplainRequest {
  code_snippet: string
  error_trace: string
  author?: string | null
}

export interface ErrorExplainResponse {
  root_cause: string
  plain_english_explanation: string
  suggested_fix_code: string
}
