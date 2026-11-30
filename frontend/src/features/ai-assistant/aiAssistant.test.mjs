import assert from 'node:assert/strict'
import { readdir } from 'node:fs/promises'
import { test } from 'node:test'
import { JSDOM } from 'jsdom'
import { createHttpAiAssistantApi } from './api.ts'

test('the built AI Assistant validates and submits both forms without network requests', async t => {
  const dom = new JSDOM('<div id="root"></div>', {
    url: 'http://localhost:5173/ai-assistant',
  })
  const { window } = dom
  t.after(() => window.close())
  const document = window.document
  const networkCalls = []
  const blockNetwork = transport => function () {
    networkCalls.push(transport)
    throw new Error('Mock submissions must stay in the browser.')
  }
  window.fetch = blockNetwork('fetch')
  window.XMLHttpRequest.prototype.send = blockNetwork('XMLHttpRequest')
  window.navigator.sendBeacon = blockNetwork('sendBeacon')
  window.WebSocket = blockNetwork('WebSocket')
  window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} })

  const globals = {
    window,
    document,
    navigator: window.navigator,
    localStorage: window.localStorage,
    MutationObserver: window.MutationObserver,
    HTMLElement: window.HTMLElement,
    FormData: window.FormData,
    XMLHttpRequest: window.XMLHttpRequest,
    fetch: window.fetch,
    WebSocket: window.WebSocket,
  }
  for (const [name, value] of Object.entries(globals)) {
    const original = Object.getOwnPropertyDescriptor(globalThis, name)
    Object.defineProperty(globalThis, name, { configurable: true, value })
    t.after(() => {
      if (original) Object.defineProperty(globalThis, name, original)
      else delete globalThis[name]
    })
  }

  const assets = new URL('../../../dist/assets/', import.meta.url)
  const entry = (await readdir(assets)).find(name => /^index-.*\.js$/.test(name))
  assert.ok(entry, 'Vite entry bundle exists')
  await import(new URL(entry, assets).href)

  async function waitFor(selector, text) {
    for (let attempt = 0; attempt < 150; attempt++) {
      const element = [...document.querySelectorAll(selector)].find(
        node => text === undefined || node.textContent.includes(text),
      )
      if (element) return element
      await new Promise(resolve => setTimeout(resolve, 20))
    }
    assert.fail(`Timed out waiting for ${selector} ${text ?? ''}`)
  }

  function fill(name, value) {
    const field = document.querySelector(`[name="${name}"]`)
    assert.ok(field, `Field ${name} exists`)
    field.value = value
  }

  function submit() {
    document.querySelector('button[type="submit"]').click()
  }

  await t.test('Suggest Code validates blank code and displays the sample result', async () => {
    await waitFor('h1', 'AI Assistant')
    await waitFor('.assistant-results', 'Submit the form')
    fill('code_snippet', '   ')
    submit()
    await waitFor('form', 'Enter a code snippet.')
    assert.equal(document.activeElement.id, 'assistant-code')

    fill('code_snippet', 'def mean(values):\n    return sum(values) / len(values)')
    fill('context', 'Python helper')
    submit()
    await waitFor('.assistant-results[aria-busy="true"]', 'Preparing a sample response')
    assert.equal(document.querySelector('button[type="submit"]').disabled, true)
    await waitFor('.assistant-results', 'Mock response')
    await waitFor('h3', 'Suggested code')
    await waitFor('h3', 'Explanation')
    assert.match(document.querySelector('pre code').textContent, /def mean/)
    assert.equal(document.querySelectorAll('.assistant-improvements li').length, 2)
    assert.deepEqual(networkCalls, [])
  })

  await t.test('Explain Error validates both required fields and displays the sample result', async () => {
    const button = await waitFor('.assistant-modes button', 'Explain Error')
    button.click()
    await waitFor('form textarea[name="error_trace"]')
    await waitFor('.assistant-results', 'Submit the form')
    assert.equal(document.querySelector('.assistant-sample'), null)
    submit()
    await waitFor('form', 'Enter a code snippet.')
    await waitFor('form', 'Enter an error trace.')

    fill('code_snippet', 'mean([])')
    submit()
    await waitFor('form', 'Enter an error trace.')
    assert.equal(document.activeElement.id, 'assistant-trace')

    fill('error_trace', 'ZeroDivisionError: division by zero')
    assert.ok(document.querySelector('[name="author"]'))
    submit()
    await waitFor('.assistant-results[aria-busy="true"]', 'Preparing a sample response')
    await waitFor('.assistant-results', 'Mock response')
    await waitFor('h3', 'Root cause')
    await waitFor('h3', 'Plain-English explanation')
    await waitFor('h3', 'Suggested fix')
    assert.match(document.querySelector('pre code').textContent, /if not values/)
    assert.deepEqual(networkCalls, [])
  })
  assert.deepEqual(networkCalls, [])
})

test('the future HTTP client sends the exact routes, payloads, and token to a stub', async () => {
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

test('the future HTTP client handles authentication, validation and server errors', async () => {
  for (const [status, message] of [[401, /session/], [403, /permission/], [422, /fields/], [500, /unavailable/]]) {
    const api = createHttpAiAssistantApi({
      baseUrl: 'https://hyperflow.example',
      getAccessToken: async () => 'test-token',
      fetchRequest: async () => new Response(null, { status }),
    })
    await assert.rejects(api.suggestCode({ code_snippet: 'pass' }), message)
  }
})
