import { lazy, Suspense, useEffect, useState } from "react";
import AppShell, { type PageKey } from "./components/AppShell";
import { getIssues } from "./api";
import { LoadingState } from "./components/ui";
import { DebugCollaborationProvider } from "./debugCollaboration";

const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage"));
const EditorPage = lazy(() => import("./features/editor/EditorPage"));
const ExperimentsPage = lazy(() => import("./features/hyperparameter-tuning/HyperparameterTuningPage"));
const MetricsPage = lazy(() => import("./features/metrics/MetricsPage"));
const DebuggingPage = lazy(() => import("./features/debugging/DebuggingPage"));
const TestingPage = lazy(() => import("./features/testing/TestingPage"));

export default function App() {
  const [currentPage, setCurrentPage] = useState<PageKey>(() => new URLSearchParams(window.location.search).has("room") ? "editor" : "overview");
  const [editorFile, setEditorFile] = useState({ filename: "untitled_model.py", code: "" });
  const [apiOnline, setApiOnline] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getIssues(controller.signal).then(() => setApiOnline(true)).catch(() => setApiOnline(false));
    return () => controller.abort();
  }, []);

  const page = {
    overview: <DashboardPage onNavigate={setCurrentPage} onOpenFile={(filename, code) => { setEditorFile({ filename, code }); setCurrentPage("editor"); }} />,
    editor: <EditorPage initialFile={editorFile} />,
    experiments: <ExperimentsPage />,
    metrics: <MetricsPage />,
    debugging: <DebuggingPage />,
    testing: <TestingPage />,
  }[currentPage];

  return <DebugCollaborationProvider><AppShell currentPage={currentPage} onNavigate={setCurrentPage} apiOnline={apiOnline}><Suspense fallback={<LoadingState label="Opening workspace…" />}>{page}</Suspense></AppShell></DebugCollaborationProvider>;
}
