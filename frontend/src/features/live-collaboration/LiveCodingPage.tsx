import { Suspense, lazy, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Button, Input, Textarea } from "@chakra-ui/react";
import * as Y from "yjs";
import { explainError, getCodeSuggestion, responseText } from "../../api";
import { InlineNotice, LoadingState, PageHeader, Panel } from "../../components/ui";
import { findPythonSyntaxIssues } from "../editor/pythonDiagnostics";
import { createLiveRoom, LiveCollaborationError } from "./api";
import { LiveCollaborationProvider, type LiveConnectionState } from "./collaborationProvider";
import "./liveCollaboration.css";

const LiveEditor = lazy(() => import("./LiveEditor"));
const palette = [
  { color: "#7c5ce7", colorLight: "#ede8ff" },
  { color: "#148a78", colorLight: "#d9f4ed" },
  { color: "#c14b66", colorLight: "#ffe5eb" },
  { color: "#2f70bf", colorLight: "#dfedff" },
  { color: "#b36b19", colorLight: "#fff0d8" },
];

function roomFromUrl() {
  return new URLSearchParams(window.location.search).get("room") ?? "";
}

function makeProvider(roomId: string, displayName: string) {
  const doc = new Y.Doc();
  const color = palette[Math.floor(Math.random() * palette.length)];
  const provider = new LiveCollaborationProvider(roomId, doc, { name: displayName, ...color });
  return { doc, provider };
}

export default function LiveCodingPage() {
  const [roomId, setRoomId] = useState(roomFromUrl);
  const [joinRoomId, setJoinRoomId] = useState(roomFromUrl);
  const [name, setName] = useState(() => localStorage.getItem("hyperflow.live-coding-name") ?? "");
  const [session, setSession] = useState<ReturnType<typeof makeProvider> | null>(null);
  const [connection, setConnection] = useState<LiveConnectionState>({ status: "connecting", connectedCount: 0, error: "" });
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [assistantPrompt, setAssistantPrompt] = useState("Review this machine-learning code and suggest a clear improvement.");
  const [suggestion, setSuggestion] = useState("");
  const [traceback, setTraceback] = useState("");
  const [explanation, setExplanation] = useState("");
  const [busy, setBusy] = useState<"suggestion" | "explanation" | "">("");
  const initializedRoom = useRef("");
  const syntaxIssues = useMemo(() => findPythonSyntaxIssues(code), [code]);
  const participantNames = useMemo(() => {
    if (!session) return [];
    const users = new Map<number, { name?: string; color?: string }>(session.provider.awareness.getStates() as Map<number, { name?: string; color?: string }>);
    return [...users.values()].filter((user) => user.name).map((user) => user.name as string);
  }, [session, connection.connectedCount, connection.status]);

  useEffect(() => {
    if (!roomId || !name.trim() || initializedRoom.current === roomId) return;
    initializedRoom.current = roomId;
    localStorage.setItem("hyperflow.live-coding-name", name.trim());
    const next = makeProvider(roomId, name.trim());
    setSession(next);
    const unsubscribe = next.provider.subscribe(setConnection);
    return () => {
      unsubscribe();
      next.provider.destroy();
      next.doc.destroy();
      if (initializedRoom.current === roomId) initializedRoom.current = "";
    };
  }, [roomId, name]);

  useEffect(() => {
    const room = roomFromUrl();
    if (room) {
      setRoomId(room);
      setJoinRoomId(room);
    }
  }, []);

  function enterRoom(id: string) {
    if (!name.trim()) {
      setError("Enter your name so teammates can identify your cursor.");
      return;
    }
    setError(""); setNotice(""); setSuggestion(""); setExplanation("");
    setRoomId(id);
    const url = new URL(window.location.href);
    url.searchParams.set("room", id);
    window.history.replaceState({}, "", url);
  }

  async function createRoom() {
    if (!name.trim()) {
      setError("Enter your name so teammates can identify your cursor.");
      return;
    }
    setError("");
    try {
      const id = await createLiveRoom();
      setJoinRoomId(id);
      enterRoom(id);
    } catch (cause) {
      setError(cause instanceof LiveCollaborationError ? cause.message : "Could not create a live coding room.");
    }
  }

  function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = joinRoomId.trim().split(/[/?#]/).filter(Boolean).pop() ?? "";
    if (!/^[A-Za-z0-9_-]{16,64}$/.test(id)) {
      setError("Paste a valid room ID or a HyperFlow invite link.");
      return;
    }
    enterRoom(id);
  }

  async function copyInvite() {
    const link = new URL(window.location.href);
    link.searchParams.set("room", roomId);
    try {
      await navigator.clipboard.writeText(link.toString());
      const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(link.hostname);
      setNotice(isLoopback
        ? "Invite copied. This localhost link only works on this computer. For teammates on the same Wi-Fi, run scripts/run-lan-demo.sh and share its LAN URL."
        : "Invite link copied. Anyone with this link can view and edit this room.");
    } catch {
      setError("Could not copy automatically. Copy the invite URL from your browser address bar.");
    }
  }

  async function askAssistant(kind: "suggestion" | "explanation") {
    setBusy(kind); setError(""); setNotice("");
    try {
      if (kind === "suggestion") {
        const result = await getCodeSuggestion(code, assistantPrompt, "openai");
        setSuggestion(responseText(result));
      } else {
        const result = await explainError(code, traceback);
        setExplanation(responseText(result));
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The assistant request failed.");
    } finally { setBusy(""); }
  }

  function applySuggestion() {
    if (!session || !suggestion) return;
    const text = session.doc.getText("python");
    session.doc.transact(() => {
      if (text.length) text.delete(0, text.length);
      text.insert(0, suggestion);
    });
    setNotice("Suggestion applied to the shared editor for everyone in the room.");
  }

  function leaveRoom() {
    setSession(null);
    setRoomId(""); setCode(""); setSuggestion(""); setExplanation(""); setError(""); setNotice("");
    const url = new URL(window.location.href);
    url.searchParams.delete("room");
    window.history.replaceState({}, "", url);
  }

  if (!session) return <>
    <PageHeader eyebrow="TEAM COLLABORATION" title="Live coding room" description="Create a room or join your teammate. Everyone in the room edits the same Python file and sees cursors update live." />
    {error && <InlineNotice tone="error">{error}</InlineNotice>}
    <div className="live-room-start">
      <Panel title="Your name" description="This appears in the participant list and beside your shared cursor.">
        <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Mikayla" maxLength={40} />
        <p className="helper-callout">The room is a shared workspace. Teammates with the invite link can read and edit its code.</p>
      </Panel>
      <Panel title="Start a room" description="Create a private-by-link room and invite your team.">
        <Button className="primary-wide" onClick={() => void createRoom()}>Create live room</Button>
      </Panel>
      <Panel title="Join a room" description="Paste a room ID or invite link from a teammate.">
        <form className="live-join-form" onSubmit={join}><Input value={joinRoomId} onChange={(event) => setJoinRoomId(event.target.value)} placeholder="Room ID or invite link" /><Button type="submit" variant="outline">Join room</Button></form>
      </Panel>
    </div>
    <div className="privacy-note"><span>◇</span><p>Room code is saved by the HyperFlow backend so teammates can reconnect. Use this feature only for code your team is comfortable sharing with everyone who has the room link.</p></div>
  </>;

  const isConnected = connection.status === "connected";
  return <>
    <PageHeader eyebrow="TEAM COLLABORATION" title="Live coding room" description="Edit together in one shared Python file. Changes and cursors sync as teammates type." action={<div className={`live-connection-badge ${isConnected ? "connected" : "connecting"}`}><span />{connection.status}{connection.connectedCount > 0 ? ` · ${connection.connectedCount} online` : ""}</div>} />
    {error && <InlineNotice tone="error">{error}</InlineNotice>}
    {notice && <InlineNotice tone="success">{notice}</InlineNotice>}
    <div className="live-room-actions"><div><strong>Room</strong><code>{roomId}</code><Button size="sm" variant="outline" onClick={() => void copyInvite()}>Copy invite link</Button></div><Button size="sm" variant="ghost" onClick={leaveRoom}>Leave room</Button></div>
    {connection.error && <div className="analysis-unavailable" role="status">{connection.error} Reconnecting automatically…</div>}
    <div className="live-coding-layout">
      <Panel className="live-editor-panel" title="Shared Python editor" description="Everyone with this room link can edit. Local syntax feedback updates for all collaborators.">
        <div className="live-participants" aria-label="Participants">
          <strong>{participantNames.length || connection.connectedCount} participant{(participantNames.length || connection.connectedCount) === 1 ? "" : "s"}</strong>
          {participantNames.map((participant, index) => <span className="live-participant" key={`${participant}-${index}`}><i style={{ background: palette[index % palette.length].color }} />{participant}</span>)}
        </div>
        <div className="live-code-toolbar"><span><i /> shared_model.py</span><span>Python · live sync</span></div>
        <Suspense fallback={<LoadingState label="Loading collaborative editor…" />}>
          <LiveEditor document={session.doc} awareness={session.provider.awareness} onChange={setCode} />
        </Suspense>
        <div className={`live-syntax-status ${syntaxIssues.length ? "invalid" : "valid"}`} role="status" aria-live="polite"><span />{!code.trim() ? "Ready for code" : syntaxIssues.length ? `${syntaxIssues.length} Python syntax issue${syntaxIssues.length === 1 ? "" : "s"} · line ${syntaxIssues[0].line}` : "Python syntax looks good"}<small>Local parser · code is not executed</small></div>
      </Panel>
      <div className="live-assistant-column">
        <Panel title="Code suggestions" description="Ask the configured AI service to review the current shared draft.">
          <label className="live-field">What should the assistant look for?<Textarea rows={3} value={assistantPrompt} onChange={(event) => setAssistantPrompt(event.target.value)} /></label>
          <Button className="primary-wide" loading={busy === "suggestion"} disabled={!code.trim() || Boolean(busy)} onClick={() => void askAssistant("suggestion")}>✦ &nbsp; Get suggestion</Button>
          {suggestion && <div className="assistant-response"><strong>Suggestion</strong><pre>{suggestion}</pre><Button size="sm" variant="outline" onClick={applySuggestion}>Apply to shared editor</Button></div>}
        </Panel>
        <Panel title="Explain an error" description="Ask for a plain-language explanation of a traceback.">
          <label className="live-field">Error or traceback<Textarea rows={4} value={traceback} onChange={(event) => setTraceback(event.target.value)} placeholder="Paste the error message or traceback…" /></label>
          <Button variant="outline" loading={busy === "explanation"} disabled={!traceback.trim() || Boolean(busy)} onClick={() => void askAssistant("explanation")}>Explain error</Button>
          {explanation && <div className="assistant-response"><strong>Explanation</strong><pre>{explanation}</pre></div>}
        </Panel>
        <p className="helper-callout">AI actions send the current shared code or traceback to your configured assistant service only when you click a button.</p>
      </div>
    </div>
    <div className="privacy-note"><span>◇</span><p>Room code is persisted on the HyperFlow backend. Anyone with the invite link can view and edit it. Use a trusted backend and share links only with your team.</p></div>
  </>;
}
