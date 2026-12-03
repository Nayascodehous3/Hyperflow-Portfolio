import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createHttpAiAssistantApi } from './api.ts'

test('the AI Assistant client sends the exact routes, payloads, and token to a stub', async () => {
  const requests = []
  const replies = [
    { suggested_code: 'pass', explanation: 'Sample', improvements: [] },
    { root_cause: 'Example', plain_english_explanation: 'Sample', suggested_fix_code: 'pass' },
  ]
  let tokensRequested = 0
  const api = createHttpAiAssistantApi({
    baseUrl: 'https://hyperflow.example',
    getAccessToken: async () => {
      tokensRequested++
      return 'test-token'
    },
    fetchRequest: async (url, options) => {
      requests.push({ url: String(url), ...options })
      return Response.json(replies[requests.length - 1])
    },
  })

  const suggestion = { code_snippet: 'x = 1', context: null }
  const explanation = { code_snippet: 'mean([])', error_trace: 'ZeroDivisionError', author: 'Test' }
  assert.deepEqual(await api.suggestCode(suggestion), replies[0])
  assert.deepEqual(await api.explainError(explanation), replies[1])
  assert.equal(tokensRequested, 2)
  for (const [index, [path, body]] of [
    ['/ai/suggest-code', suggestion],
    ['/ai/explain-error', explanation],
  ].entries()) {
    const request = requests[index]
    assert.equal(request.url, `https://hyperflow.example${path}`)
    assert.equal(request.method, 'POST')
    assert.equal(request.headers.Authorization, 'Bearer test-token')
    assert.equal(request.headers['Content-Type'], 'application/json')
    assert.deepEqual(JSON.parse(request.body), body)
  }
})

test('the AI Assistant client handles authentication, validation and server errors', async () => {
  for (const [status, message] of [[401, /session/], [403, /permission/], [422, /fields/], [500, /unavailable/]]) {
    const api = createHttpAiAssistantApi({
      baseUrl: 'https://hyperflow.example',
      getAccessToken: async () => 'test-token',
      fetchRequest: async () => new Response(null, { status }),
    })
    await assert.rejects(api.suggestCode({ code_snippet: 'pass' }), message)
  }
})
