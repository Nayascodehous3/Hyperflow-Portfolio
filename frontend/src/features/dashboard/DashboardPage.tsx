import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@chakra-ui/react";
import { getIssues } from "../../api";
import { useExperiments } from "../../hooks";
import type { DebugIssue } from "../../types";
import ExperimentTable from "../../components/ExperimentTable";
import MetricTrendChart from "../../components/MetricTrendChart";
import { EmptyState, MetricCard, PageHeader, Panel } from "../../components/ui";
import type { PageKey } from "../../components/AppShell";

const fixtureSources = import.meta.glob("../../../../demo_fixtures/**/*.py", {
  eager: true,
  query: "?raw",
  import: "default",
}) as Record<string, string>;

const familyNames: Record<string, string> = {
  cnn: "PyTorch CNN",
  gradient_boosting: "Gradient Boosting",
  mlp: "MLP classifier",
  qda: "QDA classifier",
  sgd: "SGD classifier",
  xgboost: "XGBoost classifier",
};
const tierNames: Record<string, string> = {
  perfect: "Perfect tier",
  almost_perfect: "Almost perfect tier",
  really_good: "Really good tier",
  good: "Good tier",
  okay: "Okay tier",
  bad: "Bad tier",
  horrible: "Very weak tier",
  hyperflow_contract: "Contract example",
};
const modelFiles = Object.entries(fixtureSources).flatMap(([sourceKey, source]) => {
  const match = sourceKey.match(/^\.\.\/\.\.\/\.\.\/\.\.\/demo_fixtures\/(cnn|gradient_boosting|mlp|qda|sgd|xgboost)\/([^/]+\.py)$/);
  if (!match) return [];
  const [, family, basename] = match;
  const file = `demo_fixtures/${family}/${basename}`;
  const slug = basename.replace(/\.py$/, "").replace(/^\d+_/, "").replace(/_(?:cnn|gradient_boosting|mlp|qda|sgd|xgboost)$/, "");
  const tier = tierNames[slug] ?? slug.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  return [{ name: `${tier} · ${familyNames[family]}`, model: familyNames[family], file, source }];
}).sort((left, right) => left.file.localeCompare(right.file));

export default function DashboardPage({ onNavigate, onOpenFile }: { onNavigate: (page: PageKey) => void; onOpenFile: (filename: string, code: string) => void }) {
  const { experiments, status, refresh } = useExperiments();
  const [issues, setIssues] = useState<DebugIssue[]>([]);
  const [issuesAvailable, setIssuesAvailable] = useState(false);
  const [modelFamily, setModelFamily] = useState("All models");
  const [modelSearch, setModelSearch] = useState("");
  useEffect(() => {
    getIssues().then((items) => { setIssues(items); setIssuesAvailable(true); }).catch(() => setIssuesAvailable(false));
  }, []);

  const latest = experiments[0];
  const completed = experiments.filter((run) => Number.isFinite(run.metrics?.accuracy));
  const avgAccuracy = completed.length
    ? completed.reduce((sum, run) => sum + (run.metrics?.accuracy ?? 0), 0) / completed.length
    : undefined;
  const openIssues = issues.filter((issue) => issue.status.toLowerCase() !== "resolved").length;
  const modelFamilies = ["All models", ...Object.values(familyNames)];
  const visibleModelFiles = modelFiles.filter((item) =>
    (modelFamily === "All models" || item.model === modelFamily)
    && `${item.name} ${item.file}`.toLowerCase().includes(modelSearch.toLowerCase().trim()),
  );

  return <>
    <PageHeader eyebrow="TEAM WORKSPACE" title="Good to see you, Mikayla" description="Your machine-learning workspace at a glance." action={<Button className="page-refresh" variant="outline" onClick={() => void refresh()}><RefreshCw size={14} aria-hidden="true" /> Refresh</Button>} />
    <section className="welcome-banner"><div className="welcome-copy"><span className="welcome-label">PROJECT OVERVIEW</span><h2>Build, evaluate, and improve your models.</h2><p>Keep your code, experiments, and team debugging in one place.</p><Button className="banner-button" onClick={() => onNavigate("editor")}>Open code workspace <span aria-hidden="true">→</span></Button></div><div className="banner-art" aria-hidden="true"><span className="art-orbit orbit-one"/><span className="art-orbit orbit-two"/><span className="art-core">H</span><span className="art-node node-one"/><span className="art-node node-two"/><span className="art-node node-three"/></div></section>
    <div className="section-heading"><div><h2>Project activity</h2><p>Live counts from the connected services</p></div>{status === "error" && <span className="connection-note">Waiting for backend connection</span>}</div>
    <div className="metric-grid four-columns">
      <MetricCard label="Experiments" value={status === "loading" ? "…" : String(experiments.length)} helper="Saved model runs" icon="◈" />
      <MetricCard label="Average accuracy" value={avgAccuracy === undefined ? "—" : `${(avgAccuracy * 100).toFixed(1)}%`} helper="Across completed runs" icon="⌁" />
      <MetricCard label="Latest model" value={latest?.model_name ?? "—"} helper={latest?.dataset_name ?? "No run yet"} icon="⌘" />
      <MetricCard label="Open issues" value={issuesAvailable ? String(openIssues) : "—"} helper={issuesAvailable ? "Shared with your team" : "Connect debugging API"} icon="◎" />
    </div>
    <div className="dashboard-grid">
      <Panel title="Performance trend" description="Accuracy and F1 score across recent experiment runs" action={<Button variant="ghost" size="sm" onClick={() => onNavigate("metrics")}>View metrics →</Button>}>
        <MetricTrendChart experiments={experiments} />
      </Panel>
      <Panel title="Quick actions" description="Pick up where you left off" className="quick-panel">
        <button className="quick-action" onClick={() => onNavigate("editor")}><span className="quick-icon violet">‹›</span><span><strong>Open code workspace</strong><small>Code solo or collaborate with your team</small></span><b>→</b></button>
        <button className="quick-action" onClick={() => onNavigate("experiments")}><span className="quick-icon blue">◈</span><span><strong>Run an experiment</strong><small>Evaluate a model configuration</small></span><b>→</b></button>
        <button className="quick-action" onClick={() => onNavigate("debugging")}><span className="quick-icon green">◎</span><span><strong>Share a debugging issue</strong><small>Discuss an error with your team</small></span><b>→</b></button>
      </Panel>
    </div>
    <Panel title="Model demo library" description="Open any included model example, analyze it, and run a measured evaluation. Tier names describe the starting setup; actual scores can vary.">
      <div className="model-file-controls">
        <label>Filter by family<select value={modelFamily} onChange={(event) => setModelFamily(event.target.value)}>{modelFamilies.map((family) => <option key={family}>{family}</option>)}</select></label>
        <label>Search examples<input value={modelSearch} onChange={(event) => setModelSearch(event.target.value)} placeholder="e.g. bad, CNN, XGBoost" /></label>
        <span>{visibleModelFiles.length} of {modelFiles.length} examples</span>
      </div>
      <div className="model-files-grid">{visibleModelFiles.map((item) => {
        return <article className="model-file-card" key={item.file}>
          <span className="model-file-icon" aria-hidden="true">Py</span>
          <div className="model-file-copy"><strong>{item.name}</strong><span>{item.model}</span><code>{item.file}</code></div>
          <Button size="sm" variant="outline" onClick={() => onOpenFile(item.file, item.source)}>Open</Button>
        </article>;
      })}{visibleModelFiles.length === 0 && <p className="model-files-empty">No examples match that filter.</p>}</div>
    </Panel>
    <Panel title="Recent experiments" description="The latest evaluations saved by the team" action={<Button variant="ghost" size="sm" onClick={() => onNavigate("experiments")}>All experiments →</Button>}>
      {experiments.length ? <ExperimentTable experiments={experiments.slice(0, 5)} /> : <EmptyState title="No experiment history yet" description="When the model service saves its first run, you’ll see the real results here." action={<Button size="sm" onClick={() => onNavigate("experiments")}>Set up an experiment</Button>} />}
    </Panel>
  </>;
}
