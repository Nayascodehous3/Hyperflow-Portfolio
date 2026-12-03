import { useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Button, Input, Textarea } from "@chakra-ui/react";
import * as Y from "yjs";
import { addIssueSnippet, analyzeModelScript, analyzePythonCode, createIssue, explainError, getCodeSuggestion, responseText, runModelEvaluation, type AIProvider, type AssistantChatTurn, type ModelEvaluationResult, type ModelScriptAnalysis, type RuffDiagnostic } from "../../api";
import { InlineNotice, PageHeader, Panel } from "../../components/ui";
import { useExperiments } from "../../hooks";
import { findPythonSyntaxIssues } from "./pythonDiagnostics";
import { useDebugCollaboration } from "../../debugCollaboration";
import { createLiveRoom, LiveCollaborationError } from "../live-collaboration/api";
import { LiveCollaborationProvider, type LiveConnectionState } from "../live-collaboration/collaborationProvider";
import "../live-collaboration/liveCollaboration.css";
import digitsCnnContract from "../../../../demo_fixtures/cnn/05_hyperflow_contract_cnn.py?raw";

import SmartCodeEditor from "./SmartCodeEditor";
import "../ai-assistant/assistant.css";
const userColors = ["#7c5ce7", "#148a78", "#c14b66", "#2f70bf", "#b36b19"];
const getInitialRoom = () => new URLSearchParams(window.location.search).get("room") ?? "";
const assistantModes = {
  review: "Focus on code review, correctness, preprocessing, data leakage, validation, and metric choices.",
  completion: "Focus on helping write, complete, or refactor code when the user asks for code.",
  architecture: "Focus on model architecture choices and explain trade-offs for the detected task and framework.",
  efficiency: "Focus on runtime, memory, and ML code quality improvements.",
  tuning: "Focus on hyperparameters and tuning ideas. Treat changes as untested hypotheses and use only measured history supplied here.",
} as const;
type AssistantMode = keyof typeof assistantModes;
type AssistantChatMessage = AssistantChatTurn & {
  id: string;
  provider?: AIProvider;
  suggestedCode?: string;
  improvements?: string[];
  demoMode?: boolean;
  failed?: boolean;
  applied?: boolean;
};

function inferModelFamily(source: string) {
  const patterns: [RegExp, string][] = [
    [/\b(XGBClassifier|XGBRegressor|XGBoost)\b/i, "XGBoost"],
    [/\b(GradientBoostingClassifier|GradientBoostingRegressor|HistGradientBoosting)\b/i, "Gradient Boosting"],
    [/\b(MLPClassifier|MLPRegressor|torch\.nn|keras|tensorflow)\b/i, "Neural Network / MLP"],
    [/\b(Conv2d|Conv1D|CNN|ConvNet)\b/i, "Convolutional Neural Network"],
    [/\b(QuadraticDiscriminantAnalysis|QDA)\b/i, "Quadratic Discriminant Analysis"],
    [/\b(SGDClassifier|SGDRegressor)\b/i, "SGD linear model"],
    [/\b(RandomForestClassifier|RandomForestRegressor)\b/i, "Random Forest"],
    [/\b(LogisticRegression|LinearRegression|Ridge|Lasso)\b/i, "Linear model"],
    [/\b(SVC|SVR|SVC|SupportVector)\b/i, "Support Vector Machine"],
  ];
  return patterns.find(([pattern]) => pattern.test(source))?.[1] ?? "Model not identified yet";
}

function inferFramework(source: string) {
  if (/\b(torch|pytorch)\b/i.test(source)) return "PyTorch";
  if (/\b(tensorflow|keras)\b/i.test(source)) return "TensorFlow / Keras";
  if (/\b(xgboost|XGBClassifier|XGBRegressor)\b/i.test(source)) return "XGBoost";
  if (/\bsklearn\b|from sklearn\b/i.test(source)) return "scikit-learn";
  return "Python ML (framework not identified)";
}

function inferTaskType(source: string, modelFamily: string) {
  if (/\b(text|tokenizer|transformer|nlp|embedding|sequenceclassification)\b/i.test(source)) return "text / NLP";
  if (/\b(Conv2d|Conv1d|CNN|ConvNet|image|vision|load_digits)\b/i.test(source) || modelFamily === "Convolutional Neural Network") return "image / vision";
  if (/\b(Regression|Regressor|mean_squared_error|r2_score|MSELoss|HuberLoss)\b/i.test(source)) return "regression";
  if (/\b(Classifier|classification|cross_entropy|CrossEntropyLoss|accuracy_score|predict_proba)\b/i.test(source)) return "classification";
  return "unknown";
}

function hasMatchingModel(runName: string, modelFamily: string) {
  const name = runName.toLowerCase().replace(/[^a-z0-9]/g, "");
  const aliases: Record<string, string[]> = {
    "XGBoost": ["xgboost", "xgb"],
    "Gradient Boosting": ["gradientboost", "gradient boosting"],
    "Neural Network / MLP": ["mlp", "neural", "pytorch", "tensorflow", "keras"],
    "Convolutional Neural Network": ["cnn", "conv", "pytorch", "tensorflow", "keras"],
    "Quadratic Discriminant Analysis": ["quadraticdiscriminant", "qda"],
    "SGD linear model": ["sgd"],
    "Random Forest": ["randomforest"],
    "Linear model": ["logistic", "linear", "ridge", "lasso"],
    "Support Vector Machine": ["svc", "svr", "supportvector"],
  };
  return (aliases[modelFamily] ?? [modelFamily.split(" ")[0]]).some((alias) => name.includes(alias.replace(/[^a-z0-9]/g, "")));
}

export default function EditorPage({ initialFile }: { initialFile: { filename: string; code: string } }) {
  const [code, setCode] = useState(initialFile.code);
  const [filename, setFilename] = useState(initialFile.filename);
  const uploadRef = useRef<HTMLInputElement>(null);
  const [roomId, setRoomId] = useState(getInitialRoom);
  const [roomInput, setRoomInput] = useState(getInitialRoom);
  const [displayName, setDisplayName] = useState(() => localStorage.getItem("hyperflow.live-coding-name") ?? "");
  const [liveSession, setLiveSession] = useState<{ doc: Y.Doc; provider: LiveCollaborationProvider } | null>(null);
  const [connection, setConnection] = useState<LiveConnectionState>({ status: "connecting", connectedCount: 0, error: "" });
  const initializedRoom = useRef("");
  const seedCode = useRef("");
  const [assistantMode, setAssistantMode] = useState<AssistantMode>("review");
  const [aiProvider, setAiProvider] = useState<AIProvider>("claude");
  const [inlineCompletions, setInlineCompletions] = useState(true);
  const [completionAvailability, setCompletionAvailability] = useState<{ available: boolean; message?: string }>({ available: true });
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<AssistantChatMessage[]>([]);
  const [errorText, setErrorText] = useState("");
  const [explanation, setExplanation] = useState("");
  const [busy, setBusy] = useState<"suggestion" | "explanation" | "">("");
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [ruffIssues, setRuffIssues] = useState<RuffDiagnostic[]>([]);
  const [analysisState, setAnalysisState] = useState<"idle" | "checking" | "ready" | "unavailable">("idle");
  const [analysisMessage, setAnalysisMessage] = useState("");
  const [sharingFinding, setSharingFinding] = useState("");
  const [sharedFindings, setSharedFindings] = useState<Set<string>>(() => new Set());
  const [shareNotice, setShareNotice] = useState("");
  const [evaluationAnalysis, setEvaluationAnalysis] = useState<ModelScriptAnalysis | null>(null);
  const [selectedEvaluationModelId, setSelectedEvaluationModelId] = useState("");
  const [evaluation, setEvaluation] = useState<ModelEvaluationResult | null>(null);
  const [evaluationBusy, setEvaluationBusy] = useState(false);
  const [evaluationOperation, setEvaluationOperation] = useState<"analysis" | "run" | "">("");
  const [evaluationError, setEvaluationError] = useState("");
  const { publish } = useDebugCollaboration();
  const { experiments } = useExperiments();
  const modelFamily = useMemo(() => inferModelFamily(code), [code]);
  const framework = useMemo(() => inferFramework(code), [code]);
  const taskType = useMemo(() => inferTaskType(code, modelFamily), [code, modelFamily]);
  const participants = useMemo(() => {
    if (!liveSession) return [];
    const states = liveSession.provider.awareness.getStates() as Map<number, { user?: { name?: string } }>;
    return [...states.values()].map((state) => state.user?.name).filter((name): name is string => Boolean(name));
  }, [liveSession, connection.connectedCount, connection.status]);
  const syntaxIssues = useMemo(() => findPythonSyntaxIssues(code), [code]);

  useEffect(() => {
    setFilename(initialFile.filename);
    setCode(initialFile.code);
  }, [initialFile.filename, initialFile.code]);

  useEffect(() => {
    setEvaluationAnalysis(null);
    setSelectedEvaluationModelId("");
    setEvaluation(null);
    setEvaluationError("");
  }, [code]);

  useEffect(() => {
    if (!roomId || !displayName.trim() || initializedRoom.current === roomId) return;
    initializedRoom.current = roomId;
    localStorage.setItem("hyperflow.live-coding-name", displayName.trim());
    const doc = new Y.Doc();
    const color = userColors[Math.floor(Math.random() * userColors.length)];
    const provider = new LiveCollaborationProvider(roomId, doc, { name: displayName.trim(), color, colorLight: `${color}22` });
    if (seedCode.current) {
      doc.getText("python").insert(0, seedCode.current);
      seedCode.current = "";
    }
    const unsubscribe = provider.subscribe(setConnection);
    setLiveSession({ doc, provider });
    return () => {
      unsubscribe();
      provider.destroy();
      doc.destroy();
      if (initializedRoom.current === roomId) initializedRoom.current = "";
    };
  }, [roomId, displayName]);

  useEffect(() => {
    setSharedFindings(new Set());
    if (!code.trim()) {
      setRuffIssues([]);
      setAnalysisState("idle");
      setAnalysisMessage("");
      return;
    }

    setAnalysisState("checking");
    setRuffIssues([]);
    setAnalysisMessage("");
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void analyzePythonCode(code, controller.signal)
        .then((result) => {
          setRuffIssues(result.issues);
          setAnalysisState("ready");
        })
        .catch((cause: unknown) => {
          if (controller.signal.aborted) return;
          setAnalysisMessage(cause instanceof Error ? cause.message : "Could not reach live Ruff analysis.");
          setAnalysisState("unavailable");
        });
    }, 450);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [code]);

  async function startLiveRoom() {
    if (!displayName.trim()) {
      setFailure("Enter your name before creating a shared room.");
      return;
    }
    setFailure("");
    try {
      const id = await createLiveRoom();
      seedCode.current = code;
      setRoomInput(id);
      setDisplayName(displayName.trim());
      setRoomId(id);
      const url = new URL(window.location.href);
      url.searchParams.set("room", id);
      window.history.replaceState({}, "", url);
    } catch (cause) {
      setFailure(cause instanceof LiveCollaborationError ? cause.message : "Could not create a live coding room.");
    }
  }

  function joinLiveRoom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!displayName.trim()) {
      setFailure("Enter your name before joining a shared room.");
      return;
    }
    const id = roomInput.trim().split(/[/?#]/).filter(Boolean).pop() ?? "";
    if (!/^[A-Za-z0-9_-]{16,64}$/.test(id)) {
      setFailure("Paste a valid room ID or a HyperFlow invite link.");
      return;
    }
    setFailure("");
    localStorage.setItem("hyperflow.live-coding-name", displayName.trim());
    setRoomId(id);
    const url = new URL(window.location.href);
    url.searchParams.set("room", id);
    window.history.replaceState({}, "", url);
  }

  async function copyInvite() {
    const url = new URL(window.location.href);
    url.searchParams.set("room", roomId);
    try {
      await navigator.clipboard.writeText(url.toString());
      const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(url.hostname);
      setNotice(isLoopback
        ? "Room invite copied. This localhost link only works on this computer. For teammates on the same Wi-Fi, run scripts/run-lan-demo.sh and share its LAN URL."
        : "Room invite link copied. Share it with teammates you trust.");
    } catch {
      setFailure("Could not copy automatically. Copy the invite URL from your browser address bar.");
    }
  }

  function leaveLiveRoom() {
    setRoomId("");
    setRoomInput("");
    setLiveSession(null);
    setNotice("Returned to solo workspace. Your code stays in the editor.");
    const url = new URL(window.location.href);
    url.searchParams.delete("room");
    window.history.replaceState({}, "", url);
  }

  function replaceEditorCode(nextCode: string) {
    if (liveSession) {
      const text = liveSession.doc.getText("python");
      liveSession.doc.transact(() => {
        if (text.length) text.delete(0, text.length);
        if (nextCode) text.insert(0, nextCode);
      });
    } else {
      setCode(nextCode);
    }
  }

  function applyAssistantImprovements(messageId: string, nextCode: string) {
    if (!nextCode.trim()) return;
    const previousLineCount = code.split("\n").length;
    const nextLineCount = nextCode.split("\n").length;
    replaceEditorCode(nextCode);
    setChatMessages((current) => current.map((message) => message.id === messageId ? { ...message, applied: true } : message));
    setNotice(liveSession
      ? `Replaced the shared editor with ${nextLineCount} lines of suggested code (from ${previousLineCount} lines). Everyone in the room can review it.`
      : `Replaced the editor with ${nextLineCount} lines of suggested code (from ${previousLineCount} lines). Use Undo in the editor to restore the previous code.`);
    setFailure("");
  }

  async function openModelFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.name.endsWith(".py")) {
      setFailure("Choose a Python (.py) model file.");
      return;
    }
    if (file.size > 1_000_000) {
      setFailure("This demo accepts Python files up to 1 MB.");
      return;
    }
    try {
      replaceEditorCode(await file.text());
      setFilename(file.name);
      setNotice(`Opened ${file.name} in the ${liveSession ? "shared" : "solo"} workspace.`);
      setFailure("");
    } catch {
      setFailure("Could not read that file. Try saving it as UTF-8 Python text.");
    }
  }

  function loadDigitsCnnContract() {
    if (code.trim() && !window.confirm("Replace the current editor code with the runnable Digits CNN contract example? You can undo this in the editor.")) return;
    replaceEditorCode(digitsCnnContract);
    setFilename("05_hyperflow_contract_cnn.py");
    setEvaluationAnalysis(null);
    setSelectedEvaluationModelId("");
    setEvaluation(null);
    setNotice("Loaded the runnable Digits CNN contract. Click Analyze model for evaluation, then approve the run to measure its scores.");
    setEvaluationError("");
  }

  function changeAssistantMode(event: ChangeEvent<HTMLSelectElement>) {
    setAssistantMode(event.target.value as AssistantMode);
  }

  async function askForSuggestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = chatInput.trim();
    if (!question || !code.trim() || busy) return;
    const priorConversation: AssistantChatTurn[] = chatMessages
      .filter((message) => !message.failed)
      .slice(-16)
      .map(({ role, content }) => ({ role, content }));
    const userMessage: AssistantChatMessage = { id: crypto.randomUUID(), role: "user", content: question };
    setChatMessages((current) => [...current, userMessage]);
    setChatInput("");
    setBusy("suggestion"); setNotice(""); setFailure("");
    try {
      const matchingRuns = experiments
        .filter((run) => hasMatchingModel(run.model_name, modelFamily))
        .slice(0, 8)
        .map((run) => ({
          run_id: run.id,
          model_name: run.model_name,
          dataset: run.dataset_name ?? "unspecified",
          hyperparameters: run.hyperparameters,
          measured_metrics: run.metrics ?? {},
          status: run.status ?? "unknown",
          created_at: run.created_at,
        }));
      const context = [
        `Assistant focus: ${assistantModes[assistantMode]}`,
        `Current file: ${filename}`,
        `Detected model family: ${modelFamily}`,
        `Detected framework: ${framework}`,
        `Detected ML task: ${taskType}`,
        assistantMode === "tuning"
          ? `Historical experiment results (measured values only; empty means no matching runs): ${JSON.stringify(matchingRuns)}`
          : "",
      ].filter(Boolean).join("\n\n");
      const result = await getCodeSuggestion(code, context, aiProvider, question, priorConversation);
      const payload = result && typeof result === "object" ? result as Record<string, unknown> : {};
      const assistantText = typeof payload.assistant_message === "string" && payload.assistant_message
        ? payload.assistant_message
        : typeof payload.explanation === "string" && payload.explanation
          ? payload.explanation
          : responseText(result);
      setChatMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: "assistant",
        provider: aiProvider,
        content: assistantText,
        ...(typeof payload.suggested_code === "string" && payload.suggested_code ? { suggestedCode: payload.suggested_code } : {}),
        ...(Array.isArray(payload.improvements) ? { improvements: payload.improvements.filter((item): item is string => typeof item === "string") } : {}),
        demoMode: payload.demo_mode === true,
      }]);
      if (payload.demo_mode === true) {
        setNotice(`${aiProvider === "claude" ? "Claude" : "OpenAI"} is not configured in the backend process. The assistant reply is a setup message, not a live AI response.`);
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "The assistant request failed.";
      setChatMessages((current) => [...current, { id: crypto.randomUUID(), role: "assistant", content: message, failed: true }]);
    } finally { setBusy(""); }
  }

  async function askForExplanation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy("explanation"); setNotice(""); setFailure(""); setExplanation("");
    try {
      const result = await explainError(code, errorText);
      setExplanation(responseText(result));
      setNotice("Explanation received from the assistant service.");
    } catch (cause) {
      setFailure(cause instanceof Error ? cause.message : "The explanation request failed.");
    } finally { setBusy(""); }
  }

  async function analyzeForEvaluation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setEvaluationBusy(true);
    setEvaluationOperation("analysis");
    setEvaluationError("");
    setEvaluationAnalysis(null);
    setSelectedEvaluationModelId("");
    setEvaluation(null);
    try {
      const report = await analyzeModelScript(code);
      setEvaluationAnalysis(report);
      const runnable = report.models.filter((model) => model.mode === "automatic" || model.mode === "contract");
      if (runnable.length === 1) setSelectedEvaluationModelId(runnable[0].id);
      setNotice(runnable.length
        ? "Model analysis is ready. Review the detected setup, then approve a run to measure its validation and holdout scores."
        : "Analysis finished, but this script does not have an executable model setup yet.");
    } catch (cause) {
      setEvaluationError(cause instanceof Error ? cause.message : "The model script could not be analyzed.");
    } finally {
      setEvaluationBusy(false);
      setEvaluationOperation("");
    }
  }

  async function approveAndRunEvaluation() {
    const model = evaluationAnalysis?.models.find((item) => item.id === selectedEvaluationModelId);
    if (!evaluationAnalysis || !model) {
      setEvaluationError("Analyze the script and select a detected model before running it.");
      return;
    }
    if (model.mode === "contract" && !evaluationAnalysis.contract_execution_enabled) {
      setEvaluationError("Custom contract execution is disabled. Start the backend with HYPERFLOW_TRUST_LOCAL_CONTRACTS=1, then analyze the script again.");
      return;
    }
    setEvaluationBusy(true);
    setEvaluationOperation("run");
    setEvaluationError("");
    setEvaluation(null);
    setNotice("");
    try {
      const metric = model.metrics && "accuracy" in model.metrics ? "accuracy" : Object.keys(model.metrics ?? {})[0];
      if (!metric) throw new Error("The detected model has no measurable metrics.");
      const result = await runModelEvaluation({
        source: code,
        model_id: model.id,
        source_digest: evaluationAnalysis.source_digest,
        metric,
        trust_contract: model.mode === "contract",
      });
      setEvaluation({ ...result, model_name: result.model_name || model.label, primary_metric: result.primary_metric || metric });
      setNotice("Run completed. These are measured validation and holdout scores from the model service.");
    } catch (cause) {
      setEvaluationError(cause instanceof Error ? cause.message : "The model evaluation could not be completed.");
    } finally {
      setEvaluationBusy(false);
      setEvaluationOperation("");
    }
  }

  async function shareFinding(diagnostic: RuffDiagnostic) {
    const findingKey = `${diagnostic.code}-${diagnostic.line ?? 0}`;
    setSharingFinding(findingKey);
    setShareNotice("");
    setFailure("");
    try {
      const issue = await createIssue({
        title: `${diagnostic.code} at line ${diagnostic.line ?? "unknown"}: ${diagnostic.message}`.slice(0, 200),
        description: diagnostic.message,
        diagnostic_type: "ruff",
        diagnostic_code: diagnostic.code,
        file: liveSession ? "shared_model.py" : filename,
        ...(diagnostic.line ? { line: diagnostic.line } : {}),
      });
      publish("issue.diagnostic_shared", issue.id);
      setSharedFindings((current) => new Set(current).add(findingKey));
      let snippetWarning = "";
      if (code.trim()) {
        try {
          await addIssueSnippet(issue.id, {
            author: displayName.trim() || "Project member",
            language: "python",
            filename: liveSession ? "shared_model.py" : filename,
            content: code,
          });
          publish("snippet.created", issue.id);
        } catch (cause) {
          snippetWarning = ` The issue was saved, but the backend did not attach the code snippet: ${cause instanceof Error ? cause.message : "snippet rejected"}`;
        }
      }
      setShareNotice(
        `Shared ${diagnostic.code} with Collaborative Debugging${code.trim() && !snippetWarning ? " and attached the current editor code" : "."}${snippetWarning}`,
      );
    } catch (cause) {
      setFailure(cause instanceof Error ? cause.message : "Could not share this Ruff finding.");
    } finally {
      setSharingFinding("");
    }
  }

  const hasSyntaxErrors = syntaxIssues.length > 0;
  const ruffErrors = ruffIssues.filter((issue) => issue.severity === "error").length;
  const ruffWarnings = ruffIssues.filter((issue) => issue.severity === "warning").length;
  const statusClass = !code.trim() ? "is-idle"
    : hasSyntaxErrors || ruffErrors ? "is-invalid"
      : analysisState === "checking" ? "is-checking"
        : analysisState === "unavailable" ? "is-unavailable"
          : ruffWarnings ? "is-warning" : "is-valid";
  const statusText = !code.trim() ? "Waiting for code"
    : hasSyntaxErrors ? `${syntaxIssues.length} syntax issue${syntaxIssues.length === 1 ? "" : "s"}`
      : analysisState === "checking" ? "Checking with Ruff…"
        : analysisState === "unavailable" ? "Ruff analysis unavailable"
          : ruffErrors ? `${ruffErrors} Ruff error${ruffErrors === 1 ? "" : "s"}`
            : ruffWarnings ? `No errors · ${ruffWarnings} Ruff warning${ruffWarnings === 1 ? "" : "s"}`
              : "Ruff clean · syntax looks good";
  const evaluationCandidates = evaluationAnalysis?.models.filter((model) => model.mode === "automatic" || model.mode === "contract") ?? [];
  const selectedEvaluationModel = evaluationCandidates.find((model) => model.id === selectedEvaluationModelId);
  const isUncontractedTorchClass = Boolean(evaluationAnalysis && !evaluationCandidates.length
    && /(?:^|\n)\s*(?:import torch|from torch\b)/m.test(code)
    && /\bclass\s+[A-Za-z_]\w*/.test(code));
  const isDigitsCnnScript = isUncontractedTorchClass && /\bload_digits\b/.test(code)
    && /\b(?:CNNClassifier|Conv2d)\b/.test(code);
  const renderMetrics = (title: string, metrics?: Record<string, number>) => <section className="evaluation-score-group">
    <strong>{title}</strong>
    {metrics && Object.keys(metrics).length
      ? <div className="evaluation-metrics">{Object.entries(metrics).map(([name, value]) => {
          const percent = /^(accuracy|precision|recall|f1_score|roc_auc|balanced_accuracy)$/i.test(name);
          return <div key={`${title}-${name}`}><span>{name.replaceAll("_", " ")}</span><strong>{percent ? `${(value * 100).toFixed(1)}%` : value.toFixed(4)}</strong></div>;
        })}</div>
      : <span className="evaluation-empty-metric">No {title.toLowerCase()} metrics were returned.</span>}
  </section>;

  return <>
    <PageHeader eyebrow="AI CODE WORKSPACE" title="AI Assistant" description="Open a model file or write code, get model-aware guidance, tune suggestions, live quality checks, and team collaboration." action={liveSession ? <span className={`live-connection-badge ${connection.status === "connected" ? "connected" : "connecting"}`}><span />{connection.status}{connection.connectedCount ? ` · ${connection.connectedCount} online` : ""}</span> : undefined} />
    {failure && <InlineNotice tone="error">{failure}</InlineNotice>}
    {notice && <InlineNotice tone="success">{notice}</InlineNotice>}
    {shareNotice && <InlineNotice tone="success">{shareNotice}</InlineNotice>}
    {evaluationError && <InlineNotice tone="error">Evaluation unavailable: {evaluationError}</InlineNotice>}
    <div className="workspace-collaboration-bar">
      {!liveSession ? <>
        <label>Your display name<Input value={displayName} maxLength={40} onChange={(event) => setDisplayName(event.target.value)} placeholder="e.g. Mikayla" /></label>
        <form className="workspace-join-form" onSubmit={joinLiveRoom}><Input value={roomInput} onChange={(event) => setRoomInput(event.target.value)} placeholder="Room ID or invite link" aria-label="Room ID or invite link" /><Button type="submit" variant="outline">Join room</Button></form>
        <Button className="primary-wide workspace-create-button" onClick={() => void startLiveRoom()}>Start shared room</Button>
      </> : <>
        <div className="workspace-room-info"><span className={`live-connection-badge ${connection.status === "connected" ? "connected" : "connecting"}`}><span />{connection.status}</span><strong>{participants.length || connection.connectedCount} participant{(participants.length || connection.connectedCount) === 1 ? "" : "s"}</strong>{participants.map((participant, index) => <span className="live-participant" key={`${participant}-${index}`}><i style={{ background: userColors[index % userColors.length] }} />{participant}</span>)}</div>
        <div className="workspace-room-actions"><Button size="sm" variant="outline" onClick={() => void copyInvite()}>Copy invite link</Button><Button size="sm" variant="ghost" onClick={leaveLiveRoom}>Work solo</Button></div>
      </>}
    </div>
    <Panel title="Submit model for evaluation" description="Analyze the script, review the detected model and dataset, then approve a run to calculate measured validation and holdout scores.">
      <form className="evaluation-submit-form" onSubmit={(event) => void analyzeForEvaluation(event)}>
        <div className="evaluation-submit-copy"><strong>Current file: {liveSession ? "shared_model.py" : filename}</strong><span>HyperFlow will use the dataset and evaluation procedure declared by the detected script setup.</span></div>
        <Button type="submit" loading={evaluationOperation === "analysis"} loadingText="Analyzing script…" disabled={!code.trim() || evaluationBusy} className="evaluation-submit-button">Analyze model for evaluation</Button>
      </form>
      {evaluationAnalysis && <div className="evaluation-review" aria-live="polite">
        {evaluationCandidates.length ? <>
          <label>Detected model<select value={selectedEvaluationModelId} onChange={(event) => setSelectedEvaluationModelId(event.target.value)} disabled={evaluationBusy}>
            <option value="" disabled>Select a detected model</option>
            {evaluationCandidates.map((model) => <option key={model.id} value={model.id}>{model.label} · {model.mode}</option>)}
          </select></label>
          {selectedEvaluationModel && <div className="evaluation-detected-model"><strong>{selectedEvaluationModel.label}</strong><span>Dataset: {selectedEvaluationModel.dataset_name || "not identified"}{selectedEvaluationModel.dataset_source ? ` · ${selectedEvaluationModel.dataset_source}` : ""}</span><span>Evaluation metrics: {Object.keys(selectedEvaluationModel.metrics ?? {}).join(", ") || "none declared"}</span></div>}
          {selectedEvaluationModel?.mode === "contract" && <div className="evaluation-execution-warning"><strong>Custom script execution</strong><span>Approving runs this Python contract on the backend machine with its user permissions. Only approve code you trust. The worker timeout is not a security sandbox.</span>{!evaluationAnalysis.contract_execution_enabled && <small>Contract execution is disabled. Restart the backend with HYPERFLOW_TRUST_LOCAL_CONTRACTS=1, then analyze again.</small>}</div>}
          <Button type="button" loading={evaluationOperation === "run"} loadingText="Running model…" disabled={evaluationBusy || !selectedEvaluationModel || (selectedEvaluationModel.mode === "contract" && !evaluationAnalysis.contract_execution_enabled)} className="evaluation-submit-button" onClick={() => void approveAndRunEvaluation()}>Approve and run model</Button>
        </> : <div className="evaluation-execution-warning"><strong>No executable model was detected</strong>{evaluationAnalysis.models.map((model) => <span key={model.id}>{model.label}: {model.reason || `script mode is ${model.mode}`}</span>)}{isUncontractedTorchClass ? <><span>This is a standalone PyTorch script. HyperFlow needs a model contract to control data splitting, training, and separate validation and holdout scoring; it cannot safely infer those steps from arbitrary script code.</span>{isDigitsCnnScript && <><span>Load the included Digits CNN contract directly into the editor, then analyze and run it. This replaces the current code after confirmation.</span><Button type="button" variant="outline" onClick={loadDigitsCnnContract}>Load runnable Digits CNN contract</Button></>}</> : <span>Use a supported scikit-learn setup or provide HyperFlow’s HYPERFLOW metadata and prepare_data, create_model, train, and evaluate contract.</span>}</div>}
      </div>}
      {evaluation && <div className="evaluation-result" aria-live="polite">
        <div className="evaluation-result-heading"><div><strong>{evaluation.model_name}</strong><span>{selectedEvaluationModel?.dataset_name || "Dataset from script"} · Completed</span></div><b>Measured run</b></div>
        {renderMetrics("Validation scores", evaluation.validation_metrics)}
        {renderMetrics("Holdout test scores", evaluation.test_metrics)}
        {evaluation.benchmarks && Object.keys(evaluation.benchmarks).length > 0 && <ul className="evaluation-checks">{Object.entries(evaluation.benchmarks).map(([name, benchmark]) => <li key={name} className={benchmark.passed ? "passed" : "failed"}><span>{benchmark.passed ? "✓" : "×"}</span><strong>{name}</strong><small>{benchmark.actual} · target {benchmark.threshold}</small></li>)}</ul>}
        <small className="evaluation-disclaimer">Actual scores from the saved model run · {evaluation.duration_seconds?.toFixed(2) ?? "—"}s · Run ID: {evaluation.run_id}</small>
      </div>}
    </Panel>
    <div className="editor-layout">
      <Panel title="Python editor" description="Write Python and get live syntax and Ruff feedback." className="editor-panel">
        <div className="editor-toolbar"><span className="file-tab"><i /> {liveSession ? "shared_model.py" : filename}</span><div className="editor-toolbar-actions"><span className="editor-language">Python · UTF-8{liveSession ? " · live sync" : ""}</span><input ref={uploadRef} type="file" accept=".py,text/x-python,text/plain" hidden onChange={(event) => void openModelFile(event)} /><Button size="xs" variant="outline" onClick={() => uploadRef.current?.click()}>Open .py file</Button></div></div>
        <div className={`syntax-status ${statusClass}`} role="status" aria-live="polite">
          <span className="syntax-status-dot" />
          <strong>{statusText}</strong>
          {syntaxIssues[0] && <span>Line {syntaxIssues[0].line}, column {syntaxIssues[0].column}</span>}
          {!syntaxIssues.length && ruffIssues[0] && <span>{ruffIssues[0].code} · line {ruffIssues[0].line ?? "?"}</span>}
        </div>
        <div className="editor-completion-toolbar"><label><input type="checkbox" checked={inlineCompletions} onChange={(event) => setInlineCompletions(event.target.checked)} /> Inline AI completions</label><span>{inlineCompletions ? "Pause after typing · Tab accepts · Esc dismisses" : "Inline suggestions paused"}</span>{!completionAvailability.available && completionAvailability.message && <span className="completion-unavailable">{completionAvailability.message}</span>}</div>
        <SmartCodeEditor code={code} onChange={setCode} provider={aiProvider} modelFamily={modelFamily} framework={framework} taskType={taskType} enabled={inlineCompletions} onAvailability={(available, message) => setCompletionAvailability({ available, message })} {...(liveSession ? { document: liveSession.doc, awareness: liveSession.provider.awareness } : {})} />
        {(syntaxIssues.length > 0 || ruffIssues.length > 0) && <div className="syntax-issue-list">{syntaxIssues.slice(0, 4).map((issue) => <div key={`syntax-${issue.line}-${issue.column}`}><span className="error-symbol">×</span> Python syntax issue near line {issue.line}, column {issue.column}</div>)}{ruffIssues.slice(0, 8).map((issue, index) => { const findingKey = `${issue.code}-${issue.line ?? 0}`; const alreadyShared = sharedFindings.has(findingKey); return <div key={`${findingKey}-${index}`} className={`diagnostic-row ${issue.severity === "error" ? "diagnostic-error" : "diagnostic-warning"}`}><span className={issue.severity === "error" ? "error-symbol" : "warning-symbol"}>{issue.severity === "error" ? "×" : "!"}</span><span className="diagnostic-copy"><strong>{issue.code}{issue.line ? ` · line ${issue.line}` : ""}</strong>: {issue.message}</span><Button size="sm" variant="ghost" loading={sharingFinding === findingKey} disabled={!code.trim() || Boolean(sharingFinding) || alreadyShared} onClick={() => void shareFinding(issue)}>{alreadyShared ? "Shared" : "Share with team"}</Button></div>; })}</div>}
        {analysisState === "unavailable" && <div className="analysis-unavailable" role="status">{analysisMessage} Live Ruff checks need the backend and Ruff installed in its Python environment.</div>}
        <div className="editor-footer"><span>{code.split("\n").length} lines</span><span>Python · Ruff + syntax (does not execute code)</span></div>
      </Panel>
      <div className="assistant-column">
        <Panel title="AI coding chat" description="Chat about the code in your editor. Ask for ML-specific help, explanations, or code changes.">
          <form className="assistant-form" onSubmit={askForSuggestion}>
            <label>AI provider<select className="assistant-mode-select" value={aiProvider} onChange={(event) => setAiProvider(event.target.value as AIProvider)}><option value="openai">OpenAI</option><option value="claude">Claude</option></select></label>
            <div className="model-context-chip"><span>Detected model · framework · task</span><strong>{modelFamily} · {framework} · {taskType}</strong></div>
            <label>Focus<select className="assistant-mode-select" value={assistantMode} onChange={changeAssistantMode}><option value="review">Code review</option><option value="completion">Code writing and completion</option><option value="architecture">Model architecture</option><option value="efficiency">Performance and code quality</option><option value="tuning">Hyperparameter tuning</option></select></label>
            <div className="assistant-chat-log" role="log" aria-live="polite" aria-label="AI coding conversation">
              {chatMessages.length ? chatMessages.map((message) => <article className={`assistant-chat-message ${message.role}${message.failed ? " failed" : ""}`} key={message.id}>
                <strong>{message.role === "user" ? "You" : message.failed ? "Request error" : message.demoMode ? "Setup needed" : message.provider === "claude" ? "Claude" : "OpenAI"}</strong>
                <p>{message.content}</p>
                {message.improvements?.length ? <ul>{message.improvements.map((item, index) => <li key={`${message.id}-${index}`}>{item}</li>)}</ul> : null}
                {message.suggestedCode && <div className="assistant-chat-code"><span>Suggested full-file improvements · review before applying</span><pre>{message.suggestedCode}</pre><span>Applying replaces all code currently in the {liveSession ? "shared " : ""}editor.</span><Button type="button" size="sm" variant="outline" disabled={message.applied} onClick={() => applyAssistantImprovements(message.id, message.suggestedCode!)}>{message.applied ? "Added to editor" : "Replace editor with improvements"}</Button>{message.applied && <small className="assistant-code-applied">Applied to the editor. Review the updated code before running it.</small>}</div>}
              </article>) : <div className="assistant-chat-empty"><strong>Ask about the code you’re working on</strong><span>Your current file and detected model/framework are included with each message.</span><span>For example: “How can I prevent data leakage here?” or “Rewrite the training loop to add early stopping.”</span></div>}
              {busy === "suggestion" && <div className="assistant-chat-message assistant thinking"><strong>{aiProvider === "claude" ? "Claude" : "OpenAI"}</strong><p>Reviewing your code and chat…</p></div>}
            </div>
            <label>Your message<Textarea rows={3} value={chatInput} onChange={(event) => setChatInput(event.target.value)} placeholder="Ask a question or request a code change…" /></label>
            <Button type="submit" loading={busy === "suggestion"} loadingText="Thinking…" disabled={!code.trim() || !chatInput.trim() || busy !== ""} className="primary-wide">Send message</Button>
          </form>
          <p className="helper-callout">Recent chat turns and the current editor code are sent only when you send a message. Suggested code stays a preview until you apply it; inline completions still use Tab to accept. Provider keys stay on the server.</p>
        </Panel>
        <Panel title="Explain an error" description="Share a traceback with the relevant code for a plain-language explanation.">
          <form className="assistant-form" onSubmit={askForExplanation}>
            <label>Error or traceback<Textarea rows={4} value={errorText} onChange={(event) => setErrorText(event.target.value)} placeholder="Paste the error message or traceback…" /></label>
            <Button type="submit" variant="outline" loading={busy === "explanation"} loadingText="Explaining…" disabled={!errorText.trim() || busy !== ""}>Explain error</Button>
          </form>
          {explanation && <div className="assistant-response"><strong>Explanation</strong><pre>{explanation}</pre></div>}
        </Panel>
      </div>
    </div>
    <div className="privacy-note"><span>◇</span><p>Live Ruff checks and enabled inline completions send draft code to the configured HyperFlow backend after a short pause in typing. Choose OpenAI or Claude for AI actions; suggestions are previews and are never applied unless you accept them. Shared room links allow anyone with the link to edit together. Code is analyzed, not executed, by Ruff.</p></div>
  </>;
}
