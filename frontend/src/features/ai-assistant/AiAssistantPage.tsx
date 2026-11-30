import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Box, Button, Field, Heading, Input, Stack, Text, Textarea } from '@chakra-ui/react'
import type { AiAssistantApi } from './api'
import { mockAiAssistantApi } from './mockApi'
import type { CodeSuggestionResponse, ErrorExplainResponse } from './types'
import './assistant.css'

type Mode = 'suggest' | 'explain'
type Result =
  | { mode: 'suggest'; data: CodeSuggestionResponse }
  | { mode: 'explain'; data: ErrorExplainResponse }

function CodeBlock({ children }: { children: string }) {
  return <pre className="assistant-code"><code>{children}</code></pre>
}

function ResultSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="assistant-result-section">
      <Heading as="h3" size="sm">{title}</Heading>
      {children}
    </section>
  )
}

export function AiAssistantPage({ api = mockAiAssistantApi }: { api?: AiAssistantApi }) {
  const [mode, setMode] = useState<Mode>('suggest')
  const isMock = api === mockAiAssistantApi

  return (
    <>
      <Box as="header" className="page-heading">
        <Heading as="h1" tabIndex={-1}>AI Assistant</Heading>
        <Text>
          {isMock
            ? 'Try code suggestions and error explanations with local sample responses.'
            : 'Get code suggestions and error explanations.'}
        </Text>
      </Box>

      <div className="assistant-modes" role="group" aria-label="Assistant task">
        <Button aria-pressed={mode === 'suggest'} onClick={() => setMode('suggest')} size="sm">
          Suggest Code
        </Button>
        <Button aria-pressed={mode === 'explain'} onClick={() => setMode('explain')} size="sm">
          Explain Error
        </Button>
      </div>

      <AssistantTask key={mode} mode={mode} api={api} />
    </>
  )
}

function AssistantTask({ mode, api }: { mode: Mode; api: AiAssistantApi }) {
  const isMock = api === mockAiAssistantApi
  const isSuggestion = mode === 'suggest'
  const [validation, setValidation] = useState({ code: false, trace: false })
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result>()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return

    const form = event.currentTarget
    const fields = new FormData(form)
    const code = String(fields.get('code_snippet') ?? '')
    const trace = String(fields.get('error_trace') ?? '')
    const context = String(fields.get('context') ?? '').trim()
    const author = String(fields.get('author') ?? '').trim()
    const invalid = { code: !code.trim(), trace: !isSuggestion && !trace.trim() }
    setValidation(invalid)
    setError('')
    setResult(undefined)

    if (invalid.code || invalid.trace) {
      form.querySelector<HTMLElement>(invalid.code ? '#assistant-code' : '#assistant-trace')?.focus()
      return
    }

    setPending(true)
    try {
      if (isSuggestion) {
        const data = await api.suggestCode({ code_snippet: code, ...(context && { context }) })
        setResult({ mode: 'suggest', data })
      } else {
        const data = await api.explainError({ code_snippet: code, error_trace: trace, ...(author && { author }) })
        setResult({ mode: 'explain', data })
      }
    } catch {
      setError('The assistant could not return a response. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="assistant-grid">
      <section className="assistant-panel" aria-labelledby="assistant-form-title">
        <Heading id="assistant-form-title" as="h2" size="md">
          {isSuggestion ? 'Suggest Code' : 'Explain Error'}
        </Heading>
        <form noValidate onSubmit={submit} aria-labelledby="assistant-form-title">
          <Stack gap="4" mt="4">
            <Field.Root invalid={validation.code} required>
              <Field.Label htmlFor="assistant-code">Code snippet <Field.RequiredIndicator /></Field.Label>
              <Textarea
                id="assistant-code"
                name="code_snippet"
                placeholder="Paste a Python code snippet"
                rows={6}
                className="assistant-editor"
                onChange={() => setValidation(current => ({ ...current, code: false }))}
              />
              <Field.ErrorText>Enter a code snippet.</Field.ErrorText>
            </Field.Root>
            {isSuggestion ? (
              <Field.Root>
                <Field.Label htmlFor="assistant-context">Context (optional)</Field.Label>
                <Input id="assistant-context" name="context" placeholder="For example, a scikit-learn pipeline" />
              </Field.Root>
            ) : (
              <>
                <Field.Root invalid={validation.trace} required>
                  <Field.Label htmlFor="assistant-trace">Error trace <Field.RequiredIndicator /></Field.Label>
                  <Textarea
                    id="assistant-trace"
                    name="error_trace"
                    placeholder="Paste the error message or traceback"
                    rows={4}
                    className="assistant-editor"
                    onChange={() => setValidation(current => ({ ...current, trace: false }))}
                  />
                  <Field.ErrorText>Enter an error trace.</Field.ErrorText>
                </Field.Root>
                <Field.Root>
                  <Field.Label htmlFor="assistant-author">Author (optional)</Field.Label>
                  <Input id="assistant-author" name="author" placeholder="Teammate" />
                </Field.Root>
              </>
            )}
            <Button className="assistant-submit" type="submit" loading={pending} loadingText="Loading response">
              Get {isMock && 'sample '}{isSuggestion ? 'suggestion' : 'explanation'}
            </Button>
          </Stack>
        </form>
      </section>

      <section className="assistant-panel" aria-labelledby="assistant-results-title">
        <Heading id="assistant-results-title" as="h2" size="md">Results</Heading>
        <div className="assistant-results" aria-live="polite" aria-busy={pending}>
          {pending && <Text className="assistant-muted">Preparing {isMock ? 'a sample response' : 'a response'}…</Text>}
          {error && <Text className="assistant-error" role="alert">{error}</Text>}
          {!pending && !error && !result && (
            <Text className="assistant-muted">Submit the form to see {isMock ? 'a sample response' : 'a response'}.</Text>
          )}
          {result && (
            <>
              {isMock && <Text className="assistant-sample">Mock response · sample data</Text>}
              {result.mode === 'suggest' ? (
                <>
                  <ResultSection title="Suggested code"><CodeBlock>{result.data.suggested_code}</CodeBlock></ResultSection>
                  <ResultSection title="Explanation"><Text>{result.data.explanation}</Text></ResultSection>
                  <ResultSection title="Suggested improvements">
                    <ul className="assistant-improvements">
                      {result.data.improvements.map((item, index) => <li key={index}>{item}</li>)}
                    </ul>
                  </ResultSection>
                </>
              ) : (
                <>
                  <ResultSection title="Root cause"><Text>{result.data.root_cause}</Text></ResultSection>
                  <ResultSection title="Plain-English explanation"><Text>{result.data.plain_english_explanation}</Text></ResultSection>
                  <ResultSection title="Suggested fix"><CodeBlock>{result.data.suggested_fix_code}</CodeBlock></ResultSection>
                </>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  )
}
