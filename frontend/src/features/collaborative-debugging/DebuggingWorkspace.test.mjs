import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { JSDOM } from "jsdom";
import { createServer } from "vite";

let dom;
let vite;
let React;
let act;
let createRoot;
let ChakraProvider;
let defaultSystem;
let DebuggingWorkspace;
const sockets = [];

function makeIssue(index) {
  const timestamp = "2026-11-30T12:00:00Z";
  return {
    id: `issue-${index + 1}`,
    fingerprint: `fingerprint-${index + 1}`,
    title: `Issue ${index + 1}`,
    description: `Description ${index + 1}`,
    diagnostic_type: index % 2 === 0 ? "runtime_error" : "static_analysis",
    diagnostic_code: `D${index + 1}`,
    file: `demo_fixtures/sample-${index + 1}.py`,
    line: index + 1,
    column: 1,
    end_line: null,
    end_column: null,
    status: index === 0 ? "resolved" : index % 3 === 0 ? "in_progress" : "open",
    suggested_fix: null,
    documentation_url: null,
    traceback: null,
    created_at: timestamp,
    updated_at: timestamp,
    resolved_at: index === 0 ? timestamp : null,
  };
}

function makeSocket(url) {
  const listeners = new Map();
  const socket = {
    url,
    addEventListener(type, callback) {
      const callbacks = listeners.get(type) ?? [];
      callbacks.push(callback);
      listeners.set(type, callbacks);
    },
    emit(type, event = {}) {
      for (const callback of listeners.get(type) ?? []) callback(event);
    },
    close() {
      socket.emit("close");
    },
  };
  sockets.push(socket);
  queueMicrotask(() => socket.emit("open"));
  return socket;
}

function makeApi(issues, overrides = {}) {
  const calls = {
    listIssues: [],
    issueReads: [],
    comments: [],
    snippets: [],
    updates: [],
  };
  const state = { comments: [], snippets: [] };
  let nextId = 1;
  const api = {
    async getIssueSummary() {
      return {
        total_issues: issues.length,
        open_issues: issues.filter((item) => item.status === "open").length,
        in_progress_issues: issues.filter((item) => item.status === "in_progress").length,
        resolved_issues: issues.filter((item) => item.status === "resolved").length,
        closed_issues: issues.filter((item) => item.status === "closed").length,
        resolution_rate: issues.length
          ? issues.filter((item) => ["resolved", "closed"].includes(item.status)).length / issues.length
          : 0,
      };
    },
    async listIssues({ limit, offset }) {
      calls.listIssues.push({ limit, offset });
      return { issues: issues.slice(offset, offset + limit) };
    },
    async getIssue(issueId) {
      calls.issueReads.push(issueId);
      return issues.find((item) => item.id === issueId);
    },
    async listComments(issueId) {
      return {
        comments: state.comments.filter((item) => item.issue_id === issueId),
      };
    },
    async listSnippets(issueId) {
      return {
        snippets: state.snippets.filter((item) => item.issue_id === issueId),
      };
    },
    async updateIssue(issueId, request) {
      const updated = { ...issues.find((item) => item.id === issueId), ...request };
      calls.updates.push(updated);
      return updated;
    },
    async explainIssue(issueId) {
      return {
        issue_id: issueId,
        explanation: "Example only.",
        root_cause: "Mock root cause.",
        suggested_fix: "Review the demonstration.",
        prevention_tips: [],
        provider: "mock",
        generated_at: "2026-11-30T12:00:00Z",
      };
    },
    async createSnippet(issueId, request) {
      const snippet = {
        id: `snippet-${nextId++}`,
        issue_id: issueId,
        ...request,
        created_at: "2026-11-30T12:00:00Z",
      };
      calls.snippets.push(snippet);
      state.snippets.push(snippet);
      return snippet;
    },
    async createComment(issueId, request) {
      const comment = {
        id: `comment-${nextId++}`,
        issue_id: issueId,
        ...request,
        created_at: "2026-11-30T12:00:00Z",
        updated_at: "2026-11-30T12:00:00Z",
      };
      calls.comments.push(comment);
      state.comments.push(comment);
      return comment;
    },
    async analyzeStatic() {
      return {
        file: "demo_fixtures/sample_debug_error.py",
        diagnostics_found: 0,
        new_issue_count: 0,
        existing_issue_count: 0,
        issues: [],
      };
    },
    async analyzeRuntime() {
      return {
        file: "demo_fixtures/sample_debug_clean.py",
        outcome: "completed",
        issue: null,
        issue_created: false,
      };
    },
    ...overrides,
  };
  return { api, calls, state };
}

async function waitFor(assertion, message = "condition") {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    try {
      return assertion();
    } catch {
      await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 10));
      });
    }
  }
  assert.fail(`Timed out waiting for ${message}`);
}

async function renderWorkspace(api, t) {
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  t.after(async () => {
    await act(async () => root.unmount());
    container.remove();
    sockets.length = 0;
  });
  await act(async () => {
    root.render(
      React.createElement(
        ChakraProvider,
        { value: defaultSystem },
        React.createElement(DebuggingWorkspace, {
          api,
          createSocket: makeSocket,
        }),
      ),
    );
  });
  return container;
}

async function setValue(element, value) {
  const prototype =
    element instanceof window.HTMLTextAreaElement
      ? window.HTMLTextAreaElement.prototype
      : element instanceof window.HTMLSelectElement
        ? window.HTMLSelectElement.prototype
        : window.HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, "value").set.call(element, value);
  await act(async () => {
    element.dispatchEvent(
      new window.Event(element.tagName === "SELECT" ? "change" : "input", {
        bubbles: true,
      }),
    );
  });
}

async function click(element) {
  await act(async () => element.click());
}

before(async () => {
  dom = new JSDOM("<!doctype html><html><body></body></html>", {
    url: "http://localhost:5173/collaborative-debugging",
    pretendToBeVisual: true,
  });
  const globals = {
    window: dom.window,
    document: dom.window.document,
    navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement,
    HTMLInputElement: dom.window.HTMLInputElement,
    HTMLTextAreaElement: dom.window.HTMLTextAreaElement,
    HTMLSelectElement: dom.window.HTMLSelectElement,
    MutationObserver: dom.window.MutationObserver,
    getComputedStyle: dom.window.getComputedStyle.bind(dom.window),
    IS_REACT_ACT_ENVIRONMENT: true,
  };
  for (const [name, value] of Object.entries(globals)) {
    Object.defineProperty(globalThis, name, {
      configurable: true,
      writable: true,
      value,
    });
  }
  dom.window.matchMedia = () => ({
    matches: false,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
  });
  dom.window.requestAnimationFrame = (callback) =>
    setTimeout(() => callback(Date.now()), 0);
  dom.window.cancelAnimationFrame = clearTimeout;

  React = await import("react");
  act = React.act;
  ({ ChakraProvider, defaultSystem } = await import("@chakra-ui/react"));
  ({ createRoot } = await import("react-dom/client"));
  vite = await createServer({
    configFile: "vite.config.ts",
    server: { middlewareMode: true },
    appType: "custom",
  });
  ({ DebuggingWorkspace } = await vite.ssrLoadModule(
    "/src/features/collaborative-debugging/DebuggingWorkspace.tsx",
  ));
});

after(async () => {
  await vite?.close();
  dom?.window.close();
});

test("paginates exactly and beyond a full page, filters loaded issues, and syncs status drafts", async (t) => {
  const issues = Array.from({ length: 51 }, (_, index) => makeIssue(index));
  const { api, calls, state } = makeApi(issues);
  const container = await renderWorkspace(api, t);

  await waitFor(
    () => assert.equal(container.querySelectorAll(".debugging-issue-item").length, 50),
    "first issue page",
  );
  assert.deepEqual(calls.listIssues[0], { limit: 51, offset: 0 });
  const next = [...container.querySelectorAll("button")].find(
    (button) => button.textContent.trim() === "Next",
  );
  assert.equal(next.disabled, false);

  const statusDraft = container.querySelector(".debugging-status-controls select");
  assert.equal(statusDraft.value, "resolved");
  const secondIssue = [...container.querySelectorAll(".debugging-issue-item")][1];
  await click(secondIssue);
  assert.equal(statusDraft.value, "open");
  await setValue(statusDraft, "closed");
  const saveStatus = [...container.querySelectorAll("button")].find(
    (button) => button.textContent.trim() === "Save status",
  );
  await click(saveStatus);
  await waitFor(() => assert.equal(calls.updates.length, 1), "status update");
  assert.equal(calls.updates[0].status, "closed");
  assert.ok(container.querySelector(".debugging-status-closed"));

  const search = container.querySelector('input[placeholder^="Title, file"]');
  await setValue(search, "Issue 2");
  assert.ok(container.querySelectorAll(".debugging-issue-item").length > 0);
  await setValue(search, "");
  const statusFilter = container.querySelectorAll(".debugging-filters select")[0];
  await setValue(statusFilter, "resolved");
  assert.equal(container.querySelectorAll(".debugging-issue-item").length, 1);
  assert.match(
    container.querySelector(".debugging-issue-item").textContent,
    /resolved/,
  );
  await setValue(statusFilter, "all");
  const typeFilter = container.querySelectorAll(".debugging-filters select")[1];
  await setValue(typeFilter, "runtime_error");
  assert.ok(
    [...container.querySelectorAll(".debugging-issue-item")].every((item) =>
      item.textContent.includes("runtime_error"),
    ),
  );
  await setValue(typeFilter, "all");

  await click(next);
  await waitFor(
    () => assert.match(container.textContent, /Page 2/),
    "second issue page",
  );
  assert.equal(container.querySelectorAll(".debugging-issue-item").length, 1);
  assert.equal(next.disabled, true);
  assert.deepEqual(calls.listIssues.at(-1), { limit: 51, offset: 50 });

  const issueSocket = sockets
    .filter((socket) => socket.url.endsWith("/api/issues/issue-2/ws"))
    .at(-1);
  assert.ok(issueSocket);
  const readsBeforeReconnect = calls.issueReads.length;
  const missedComment = {
    id: "missed-comment",
    issue_id: "issue-2",
    author: "Offline teammate",
    body: "Recovered from REST",
    created_at: "2026-11-30T12:00:00Z",
    updated_at: "2026-11-30T12:00:00Z",
  };
  await act(async () => issueSocket.emit("close"));
  state.comments.push(missedComment);
  await waitFor(
    () => assert.ok(calls.issueReads.length > readsBeforeReconnect),
    "REST recovery after WebSocket reconnect",
  );
  await waitFor(
    () => assert.match(container.textContent, /Recovered from REST/),
    "missed comment recovery",
  );

  const exactPage = makeApi(Array.from({ length: 50 }, (_, index) => makeIssue(index)));
  const exactContainer = await renderWorkspace(exactPage.api, t);
  await waitFor(
    () => assert.equal(exactContainer.querySelectorAll(".debugging-issue-item").length, 50),
    "exactly one issue page",
  );
  const exactNext = [...exactContainer.querySelectorAll("button")].find(
    (button) => button.textContent.trim() === "Next",
  );
  assert.equal(exactNext.disabled, true);
});

test("shows backend errors without an empty-success state and labels mock explanations", async (t) => {
  const failure = new Error("Backend unavailable");
  const failingApi = makeApi([], {
    async getIssueSummary() {
      throw failure;
    },
    async listIssues() {
      throw failure;
    },
  });
  const failedContainer = await renderWorkspace(failingApi.api, t);
  await waitFor(
    () => assert.match(failedContainer.textContent, /Backend unavailable/),
    "backend error",
  );
  assert.doesNotMatch(failedContainer.textContent, /No issues yet/);

  const issue = makeIssue(0);
  const { api } = makeApi([issue]);
  const container = await renderWorkspace(api, t);
  await waitFor(
    () => assert.ok(container.querySelector(".debugging-issue-item")),
    "issue details",
  );
  const explain = [...container.querySelectorAll("button")].find(
    (button) => button.textContent.includes("Explain error"),
  );
  await click(explain);
  await waitFor(
    () => assert.match(container.textContent, /Mock mode: this sample explanation/),
    "mock explanation label",
  );
  assert.match(container.textContent, /Provider: mock/);
});

test("restricts analysis selection, disables duplicate requests, and reports analysis results", async (t) => {
  const issue = makeIssue(0);
  const staticRequests = [];
  const runtimeRequests = [];
  let releaseAnalysis;
  const analysisGate = new Promise((resolve) => {
    releaseAnalysis = resolve;
  });
  const { api } = makeApi([issue], {
    async analyzeStatic(request) {
      staticRequests.push(request);
      if (staticRequests.length > 1) throw new Error("Analyzer unavailable");
      await analysisGate;
      return {
        file: request.file,
        diagnostics_found: 1,
        new_issue_count: 0,
        existing_issue_count: 1,
        issues: [issue],
      };
    },
    async analyzeRuntime(request) {
      runtimeRequests.push(request);
      return {
        file: request.file,
        outcome: "runtime_error",
        issue,
        issue_created: false,
      };
    },
  });
  const container = await renderWorkspace(api, t);
  await waitFor(
    () => assert.ok(container.querySelector(".debugging-issue-item")),
    "selected issue",
  );
  const file = container.querySelector(
    'select[aria-label="Approved Python demonstration"]',
  );
  const staticButton = [...container.querySelectorAll("button")].find(
    (button) => button.textContent.includes("Run static analysis"),
  );
  const runtimeButton = [...container.querySelectorAll("button")].find(
    (button) => button.textContent.includes("Run runtime analysis"),
  );
  assert.equal(staticButton.disabled, true);
  assert.equal(runtimeButton.disabled, true);

  await setValue(file, "demo_fixtures/qda/01_perfect_qda.py");
  assert.equal(staticButton.disabled, true);
  assert.equal(runtimeButton.disabled, false);
  await setValue(file, "demo_fixtures/sample_debug_error.py");
  assert.equal(staticButton.disabled, false);

  await click(staticButton);
  await waitFor(() => assert.equal(staticRequests.length, 1), "static request");
  assert.equal(staticButton.disabled, true);
  await click(staticButton);
  assert.equal(staticRequests.length, 1);
  await act(async () => {
    releaseAnalysis();
    await analysisGate;
  });
  const analysisStatus = container.querySelector(
    '.debugging-analysis [role="status"]',
  );
  await waitFor(
    () => assert.match(analysisStatus.textContent, /1: 0 new, 1 already recorded/),
    "static analysis result",
  );

  await click(runtimeButton);
  await waitFor(() => assert.equal(runtimeRequests.length, 1), "runtime request");
  const runtimeStatus = container.querySelector(
    '.debugging-analysis [role="status"]',
  );
  await waitFor(
    () => assert.match(runtimeStatus.textContent, /matched an existing issue/),
    "runtime result",
  );
  assert.deepEqual(runtimeRequests[0], {
    file: "demo_fixtures/sample_debug_error.py",
  });

  await click(staticButton);
  await waitFor(
    () =>
      assert.match(
        container.querySelector('.debugging-analysis [role="alert"]').textContent,
        /Analyzer unavailable/,
      ),
    "analysis error",
  );
});

test("validates whitespace, prevents duplicate pending submissions, and renders shared text inertly", async (t) => {
  const issue = makeIssue(0);
  let releaseComment;
  const commentGate = new Promise((resolve) => {
    releaseComment = resolve;
  });
  let createdComment;
  const { api, calls } = makeApi([issue], {
    async createComment(issueId, request) {
      calls.comments.push(request);
      await commentGate;
      createdComment = {
        id: "comment-1",
        issue_id: issueId,
        ...request,
        created_at: "2026-11-30T12:00:00Z",
        updated_at: "2026-11-30T12:00:00Z",
      };
      return createdComment;
    },
  });
  const container = await renderWorkspace(api, t);
  await waitFor(
    () => assert.ok(container.querySelector(".debugging-issue-item")),
    "selected issue",
  );
  const snippetPanel = container.querySelector(
    '[aria-labelledby="code-sharing-heading"]',
  );
  const commentPanel = container.querySelector(
    '[aria-labelledby="discussion-heading"]',
  );
  const field = (panel, labelText) =>
    [...panel.querySelectorAll("label")].find((label) =>
      label.textContent.includes(labelText),
    ).querySelector("input, textarea");
  const snippetButton = snippetPanel.querySelector('button[type="submit"]');
  const commentButton = commentPanel.querySelector('button[type="submit"]');

  await setValue(field(snippetPanel, "Author"), "   ");
  await setValue(field(snippetPanel, "Filename"), " ");
  await setValue(field(snippetPanel, "Code"), "  ");
  await click(snippetButton);
  assert.match(snippetPanel.textContent, /Author, filename, and code are required/);
  assert.equal(calls.snippets.length, 0);

  await setValue(field(commentPanel, "Author"), "   ");
  await setValue(field(commentPanel, "Comment"), " ");
  await click(commentButton);
  assert.match(commentPanel.textContent, /Author and comment are required/);
  assert.equal(calls.comments.length, 0);

  await setValue(field(snippetPanel, "Author"), "Member 5");
  await setValue(field(snippetPanel, "Filename"), "src/example.py");
  await setValue(field(snippetPanel, "Code"), "def demo():\n    return 1");
  await click(snippetButton);
  await waitFor(
    () => assert.match(snippetPanel.textContent, /src\/example.py/),
    "saved snippet",
  );
  assert.equal(
    calls.snippets[0].content,
    "def demo():\n    return 1",
  );

  await setValue(field(commentPanel, "Author"), "Member 5");
  await setValue(field(commentPanel, "Comment"), "<img src=x onerror=alert(1)>");
  await click(commentButton);
  await waitFor(() => assert.equal(calls.comments.length, 1), "comment request");
  assert.equal(commentButton.disabled, true);
  await click(commentButton);
  assert.equal(calls.comments.length, 1);
  await act(async () => {
    releaseComment();
    await commentGate;
  });
  await waitFor(
    () => assert.ok(commentPanel.querySelector(".debugging-comment-text")),
    "saved comment",
  );
  assert.equal(commentPanel.querySelector("img"), null);
  assert.equal(
    commentPanel.querySelector(".debugging-comment-text").textContent,
    "<img src=x onerror=alert(1)>",
  );
  const issueSocket = sockets.find((socket) =>
    socket.url.endsWith(`/api/issues/${issue.id}/ws`),
  );
  await act(async () => {
    issueSocket.emit("message", {
      data: JSON.stringify({ type: "comment.created", data: createdComment }),
    });
  });
  assert.equal(commentPanel.querySelectorAll("ol > li").length, 1);
});
