import { useMemo, useState, type FormEvent } from "react";
import { Button, Input } from "@chakra-ui/react";
import { optimizeExperiments, recommendHyperparameters, startExperiment } from "../../api";
import { useExperiments } from "../../hooks";
import ExperimentTable, { formatMetric } from "../../components/ExperimentTable";
import { EmptyState, InlineNotice, LoadingState, PageHeader, Panel } from "../../components/ui";
import type { ExperimentRun, HyperparameterRecommendation } from "../../types";

const MODEL_NAME = "GradientBoostingClassifier";

function historyForAi(runs: ExperimentRun[]) {
  return runs.filter((run) =>
    Number.isFinite(run.metrics?.accuracy)
    && Number.isFinite(run.metrics?.precision)
    && Number.isFinite(run.metrics?.recall)
    && Number.isFinite(run.metrics?.roc_auc),
  ).slice(0, 20).map((run, index) => ({
    run_id: Number.isFinite(Number(run.id)) ? Number(run.id) : index + 1,
    hyperparameters: run.hyperparameters,
    accuracy: run.metrics!.accuracy!,
    precision: run.metrics!.precision!,
    recall: run.metrics!.recall!,
    roc_auc: run.metrics!.roc_auc!,
  }));
}

export default function ExperimentsPage() {
  const { experiments, status, error, refresh } = useExperiments();
  const [learningRate, setLearningRate] = useState("0.1");
  const [estimators, setEstimators] = useState("100");
  const [depth, setDepth] = useState("3");
  const [trials, setTrials] = useState("5");
  const [objective, setObjective] = useState<"accuracy" | "f1_score">("f1_score");
  const [submitting, setSubmitting] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [askingAi, setAskingAi] = useState(false);
  const [recommendation, setRecommendation] = useState<HyperparameterRecommendation | null>(null);
  const [message, setMessage] = useState("");
  const [actionError, setActionError] = useState("");

  const completedRuns = useMemo(
    () => experiments.filter((run) => run.status === "completed" && run.metrics),
    [experiments],
  );
  const bestHistoricalRun = useMemo(() => {
    if (!completedRuns.length) return undefined;
    return [...completedRuns].sort((a, b) =>
      (b.metrics?.[objective] ?? 0) - (a.metrics?.[objective] ?? 0),
    )[0];
  }, [completedRuns, objective]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setMessage("");
    setActionError("");
    try {
      const run = await startExperiment({
        model_name: MODEL_NAME,
        dataset_ref: "wine",
        hyperparameters: {
          learning_rate: Number(learningRate),
          n_estimators: Number(estimators),
          max_depth: Number(depth),
        },
        evaluation: { test_size: 0.25, stratify: true, random_state: 42 },
        objective,
      });
      setMessage("Run " + run.id + " completed with measured results.");
      await refresh();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "The experiment could not be started.");
    } finally {
      setSubmitting(false);
    }
  }

  async function askForRecommendation() {
    setAskingAi(true);
    setActionError("");
    setMessage("");
    try {
      const runs = historyForAi(completedRuns);
      const result = await recommendHyperparameters({ model_name: MODEL_NAME, runs });
      setRecommendation(result);
      setLearningRate(String(result.recommended_params.learning_rate ?? learningRate));
      setEstimators(String(result.recommended_params.n_estimators ?? estimators));
      setDepth(String(result.recommended_params.max_depth ?? depth));
      setMessage(runs.length
        ? "AI proposal used " + runs.length + " measured historical runs; it is untested until evaluated."
        : "AI proposed starter settings. There is no measured history yet, so this is not evidence of improvement.");
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "The AI recommendation could not be generated.");
    } finally {
      setAskingAi(false);
    }
  }

  async function runAutomatedTuning() {
    setOptimizing(true);
    setActionError("");
    setMessage("");
    try {
      let aiParams = recommendation?.recommended_params;
      let aiNote = "";
      if (!aiParams) {
        try {
          const proposed = await recommendHyperparameters({
            model_name: MODEL_NAME,
            runs: historyForAi(completedRuns),
          });
          setRecommendation(proposed);
          setLearningRate(String(proposed.recommended_params.learning_rate ?? learningRate));
          setEstimators(String(proposed.recommended_params.n_estimators ?? estimators));
          setDepth(String(proposed.recommended_params.max_depth ?? depth));
          aiParams = proposed.recommended_params;
        } catch (cause) {
          aiNote = " The AI proposal was unavailable, so the bandit used its built-in search space. ";
          console.warn("LLM proposal unavailable; continuing with bandit search.", cause);
        }
      }
      const result = await optimizeExperiments({
        model_name: MODEL_NAME,
        dataset_ref: "wine",
        trials: Number(trials),
        objective,
        exploration_rate: 0.2,
        ...(aiParams ? { suggested_params: aiParams } : {}),
      });
      setMessage(
        "Completed " + result.trials_completed + " measured trials. " + aiNote + "Best validation "
        + (objective === "f1_score" ? "F1 score" : "accuracy") + " was "
        + formatMetric(result.best_run.validation_metrics?.[objective]) + ". The selected configuration's holdout score was "
        + formatMetric(result.best_run.metrics?.[objective]) + ". Policy: "
        + result.policy.replaceAll("_", " ") + " with "
        + Math.round(result.exploration_rate * 100) + "% exploration.",
      );
      await refresh();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Automated tuning could not be completed.");
    } finally {
      setOptimizing(false);
    }
  }

  return <>
    <PageHeader eyebrow="MODEL LAB" title="Hyperparameter Tuning" description="Use LLM recommendations and a feedback-driven search to evaluate Gradient Boosting configurations against measured results." />
    {actionError && <InlineNotice tone="error">{actionError}</InlineNotice>}
    {message && <InlineNotice tone="success">{message}</InlineNotice>}
    {status === "error" && <InlineNotice tone="error">Could not load experiment history: {error}</InlineNotice>}

    <div className="experiment-layout">
      <Panel title="Experiment setup" description="Train Gradient Boosting on the Wine dataset with a fixed split for fair comparisons.">
        <form className="experiment-form" onSubmit={(event) => void submit(event)}>
          <label>Model<Input value={MODEL_NAME} readOnly /></label>
          <label>Dataset<Input value="Wine classification demo" readOnly /><small>Built-in scikit-learn dataset; not a user-uploaded dataset.</small></label>
          <div className="form-section-label">HYPERPARAMETERS</div>
          <div className="field-grid">
            <label>Learning rate<Input type="number" min="0.001" max="1" step="0.001" value={learningRate} onChange={(event) => setLearningRate(event.target.value)} required /></label>
            <label>Number of estimators<Input type="number" min="1" max="500" step="1" value={estimators} onChange={(event) => setEstimators(event.target.value)} required /></label>
            <label>Maximum tree depth<Input type="number" min="1" max="8" step="1" value={depth} onChange={(event) => setDepth(event.target.value)} required /></label>
          </div>
          <label className="experiment-select-label">Optimization metric<select value={objective} onChange={(event) => setObjective(event.target.value as "accuracy" | "f1_score")}><option value="f1_score">Weighted F1 score</option><option value="accuracy">Accuracy</option></select></label>
          <div className="evaluation-note"><span>ⓘ</span><p>Runs use fixed stratified train, validation, and holdout partitions (60/20/20; seeds 42 and 43). Automated candidates are ranked by validation score; only the selected best configuration is scored on holdout data.</p></div>
          <Button type="submit" loading={submitting} loadingText="Training and evaluating…" className="primary-wide">Run this configuration →</Button>
        </form>
      </Panel>

      <div className="tuning-side-column">
        <Panel title="AI recommendation" description="Ask the configured LLM to propose settings using actual run history.">
          <Button variant="outline" loading={askingAi} loadingText="Reviewing run history…" disabled={optimizing || submitting} onClick={() => void askForRecommendation()} className="primary-wide">✦ Get AI recommendation</Button>
          {recommendation ? <div className="assistant-response"><strong>Suggested parameters · untested</strong><pre>{Object.entries(recommendation.recommended_params).map(([key, value]) => key + ": " + String(value)).join("\n")}</pre><p>{recommendation.reasoning}</p><small>Run this configuration to see measured results. This proposal is not a score or guarantee.</small></div> : <p className="helper-callout">The recommendation is a hypothesis. HyperFlow evaluates it before displaying its performance score.</p>}
        </Panel>
        <Panel title="Automated search" description="A persisted epsilon-greedy bandit learns from validation rewards and reserves holdout data for the selected configuration.">
          <label className="experiment-select-label">Trials to run<select value={trials} onChange={(event) => setTrials(event.target.value)}>{[3, 5, 8, 12].map((value) => <option value={value} key={value}>{value} trials</option>)}</select></label>
          <ol className="workflow-list tuning-policy-list">
            <li><span>01</span><div><strong>Exploit</strong><p>Usually test settings with the strongest measured validation score so far.</p></div></li>
            <li><span>02</span><div><strong>Explore</strong><p>Use 20% of choices to try alternate settings and search for better configurations.</p></div></li>
            <li><span>03</span><div><strong>Learn</strong><p>Save each validation reward for future tuning sessions. Older holdout-only runs are ignored by the search.</p></div></li>
          </ol>
          <Button loading={optimizing} loadingText="Running adaptive trials…" disabled={submitting || askingAi} onClick={() => void runAutomatedTuning()} className="primary-wide">Start automated tuning</Button>
          <p className="helper-callout">An available AI proposal seeds the search; the bandit chooses later trials from measured validation history. Holdout scores do not steer later choices.</p>
        </Panel>
      </div>
    </div>

    {bestHistoricalRun && <div className="best-run-banner"><span>BEST HISTORICAL {objective === "f1_score" ? "F1 SCORE" : "ACCURACY"}</span><strong>{formatMetric(bestHistoricalRun.metrics?.[objective])}</strong><p>{bestHistoricalRun.model_name} · {bestHistoricalRun.dataset_name} · run {bestHistoricalRun.id}</p></div>}
    <Panel title="Experiment history" description={experiments.length + " saved " + (experiments.length === 1 ? "run" : "runs")} action={<Button size="sm" variant="outline" onClick={() => void refresh()}>↻ Refresh</Button>}>
      {status === "loading" && !experiments.length ? <LoadingState label="Loading experiments…" /> : experiments.length ? <ExperimentTable experiments={experiments} /> : <EmptyState title="No measured runs yet" description="Ask for an AI proposal, run a configuration, or start adaptive tuning. Real scores appear here after evaluation." />}
    </Panel>
  </>;
}
