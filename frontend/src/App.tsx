import { lazy, Suspense, useEffect, useState, type FormEvent } from "react";
import AppShell from "./components/AppShell";
import type { PageKey } from "./components/Sidebar";
import { getIssues } from "./api";
import { LoadingState } from "./components/ui";
import { DebugCollaborationProvider } from "./debugCollaboration";
import { getDemoAuthConfig, getDemoToken, loginToDemo } from "./demoAuth";

const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage"));
const EditorPage = lazy(() => import("./features/editor/EditorPage"));
const ExperimentsPage = lazy(() => import("./features/hyperparameter-tuning/HyperparameterTuningPage"));
const MetricsPage = lazy(() => import("./features/metrics/MetricsPage"));
const DebuggingWorkspace = lazy(() =>
  import("./features/collaborative-debugging/DebuggingWorkspace").then((module) => ({
    default: module.DebuggingWorkspace,
  })),
);
const TestingPage = lazy(() => import("./features/automated-testing/AutomatedTestingPage"));

type TuningHandoff = { resumeRunId: string } | { benchmarkSuiteId: string };

export default function App() {
  const [currentPage, setCurrentPage] = useState<PageKey>(() => new URLSearchParams(window.location.search).has("room") ? "editor" : "overview");
  const [editorFile, setEditorFile] = useState({ filename: "untitled_model.py", code: "" });
  const [tuningSource, setTuningSource] = useState("");
  const [tuningHandoff, setTuningHandoff] = useState<TuningHandoff>();
  function openTuning(handoff: TuningHandoff) {
    setTuningHandoff(handoff);
    setCurrentPage("experiments");
  }
  const [apiOnline, setApiOnline] = useState(false);
  const [authRequired, setAuthRequired] = useState<boolean | null>(null);
  const [signedIn, setSignedIn] = useState(Boolean(getDemoToken()));
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authBusy, setAuthBusy] = useState(false);

  useEffect(() => {
    getDemoAuthConfig().then(setAuthRequired).catch(() => setAuthRequired(false));
    const expire = () => setSignedIn(false);
    window.addEventListener("hyperflow-demo-session-expired", expire);
    return () => window.removeEventListener("hyperflow-demo-session-expired", expire);
  }, []);

  useEffect(() => {
    if (authRequired === null || (authRequired && !signedIn)) return;
    const controller = new AbortController();
    getIssues(controller.signal).then(() => setApiOnline(true)).catch(() => setApiOnline(false));
    return () => controller.abort();
  }, [authRequired, signedIn]);

  async function signIn(event: FormEvent) {
    event.preventDefault(); setAuthBusy(true); setAuthError("");
    try { await loginToDemo(password); setSignedIn(true); setPassword(""); }
    catch (error) { setAuthError(error instanceof Error ? error.message : "Sign-in failed."); }
    finally { setAuthBusy(false); }
  }

  if (authRequired === null) return <div className="demo-login"><section><h1>Connecting to HyperFlow…</h1><p>Checking demo access.</p></section></div>;
  if (authRequired && !signedIn) return <div className="demo-login"><form onSubmit={signIn}>
    <p className="eyebrow">HYPERFLOW CLASS DEMO</p><h1>Welcome to HyperFlow</h1>
    <p>Enter the shared demo password provided by your presenter.</p>
    <label htmlFor="demo-password">Demo password</label>
    <input id="demo-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required />
    {authError && <p className="demo-login-error" role="alert">{authError}</p>}
    <button type="submit" disabled={authBusy}>{authBusy ? "Signing in…" : "Enter demo"}</button>
  </form></div>;

  const page = {
    overview: <DashboardPage onNavigate={setCurrentPage} onOpenFile={(filename, code) => { setEditorFile({ filename, code }); setCurrentPage("editor"); }} />,
    editor: <EditorPage initialFile={editorFile} />,
    experiments: <ExperimentsPage source={tuningSource} setSource={setTuningSource}
      handoff={tuningHandoff} consumeHandoff={() => setTuningHandoff(undefined)} />,
    metrics: <MetricsPage />,
    debugging: <DebuggingWorkspace />,
    testing: <TestingPage onOpenTuning={openTuning} />,
  }[currentPage];

  return <DebugCollaborationProvider><AppShell currentPage={currentPage} onNavigate={setCurrentPage} apiOnline={apiOnline}><Suspense fallback={<LoadingState label="Opening workspace…" />}>{page}</Suspense></AppShell></DebugCollaborationProvider>;
}
