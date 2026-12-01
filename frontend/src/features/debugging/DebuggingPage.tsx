import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Button, Input, Textarea } from "@chakra-ui/react";
import { addIssueComment, addIssueSnippet, createIssue, explainError, getIssueComments, getIssueSnippets, getIssues, responseText, setIssueStatus, type IssueComment } from "../../api";
import type { CodeSnippet, DebugIssue } from "../../types";
import { EmptyState, InlineNotice, LoadingState, PageHeader, Panel, StatusTag } from "../../components/ui";
import { useDebugCollaboration } from "../../debugCollaboration";

export default function DebuggingPage() {
  const [issues, setIssues] = useState<DebugIssue[]>([]);
  const [snippets, setSnippets] = useState<Record<string, CodeSnippet[]>>({});
  const [comments, setComments] = useState<Record<string, IssueComment[]>>({});
  const [commentDrafts, setCommentDrafts] = useState<Record<string, string>>({});
  const [commentAuthor, setCommentAuthor] = useState(() => localStorage.getItem("hyperflow.debug-author") ?? "Team member");
  const [commentBusy, setCommentBusy] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [snippet, setSnippet] = useState("");
  const [sending, setSending] = useState(false);
  const [explanations, setExplanations] = useState<Record<string, string>>({});
  const { status: socketState, lastEvent, publish } = useDebugCollaboration();

  const refresh = useCallback(async () => {
    setError("");
    try {
      const items = await getIssues();
      setIssues(items);
      const snippetEntries = await Promise.all(items.map(async (issue) => {
        try { return [issue.id, await getIssueSnippets(issue.id)] as const; }
        catch { return [issue.id, []] as const; }
      }));
      const commentEntries = await Promise.all(items.map(async (issue) => {
        try { return [issue.id, await getIssueComments(issue.id)] as const; }
        catch { return [issue.id, []] as const; }
      }));
      setSnippets(Object.fromEntries(snippetEntries));
      setComments(Object.fromEntries(commentEntries));
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not load team issues."); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!lastEvent) return;
    if (["connection.opened", "issue.created", "issue.status_changed", "issue.diagnostic_shared", "snippet.created", "comment.created"].includes(lastEvent.type)) {
      void refresh();
    }
  }, [lastEvent, refresh]);

  async function shareIssue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSending(true); setError("");
    try {
      const issue = await createIssue({ title, description });
      publish("issue.created", issue.id);
      if (snippet.trim()) {
        await addIssueSnippet(issue.id, {
          author: "Member 4",
          language: "python",
          filename: "shared_snippet.py",
          content: snippet,
        });
        publish("snippet.created", issue.id);
      }
      setTitle(""); setDescription(""); setSnippet("");
      await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not share this issue."); }
    finally { setSending(false); }
  }

  async function toggleStatus(issue: DebugIssue) {
    try {
      await setIssueStatus(issue.id, ["resolved", "closed"].includes(issue.status.toLowerCase()) ? "open" : "resolved");
      publish("issue.status_changed", issue.id);
      await refresh();
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not update this issue."); }
  }

  async function explain(issue: DebugIssue) {
    try {
      const code = snippets[issue.id]?.[0]?.content ?? "";
      const trace = issue.traceback || issue.description;
      const response = await explainError(code, trace);
      setExplanations((current) => ({ ...current, [issue.id]: responseText(response) }));
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not explain this issue."); }
  }

  async function addComment(event: FormEvent<HTMLFormElement>, issue: DebugIssue) {
    event.preventDefault();
    const body = commentDrafts[issue.id]?.trim();
    if (!body) return;
    setCommentBusy(issue.id);
    setError("");
    try {
      const author = commentAuthor.trim() || "Team member";
      localStorage.setItem("hyperflow.debug-author", author);
      await addIssueComment(issue.id, { author, body });
      setCommentDrafts((current) => ({ ...current, [issue.id]: "" }));
      publish("comment.created", issue.id);
      await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not add this comment."); }
    finally { setCommentBusy(""); }
  }

  return <>
    <PageHeader eyebrow="TEAM COLLABORATION" title="Debugging room" description="Share errors, Ruff findings, and code snippets; connected teammates see changes in real time." action={<span className={`live-indicator ${socketState.startsWith("Reconnecting") ? "is-reconnecting" : "is-connected"}`}><i />{socketState}</span>} />
    {error && <InlineNotice tone="error">{error}</InlineNotice>}
    <div className="debug-layout">
      <Panel title="Share an issue" description="Create a team-visible debugging item from an error you encountered.">
        <form className="issue-form" onSubmit={shareIssue}>
          <label>Issue title<Input value={title} onChange={(event) => setTitle(event.target.value)} required placeholder="e.g. Model fit fails on this dataset" /></label>
          <label>What happened?<Textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Describe the problem and steps to reproduce it…" required /></label>
          <label>Code snippet (optional)<Textarea rows={5} value={snippet} onChange={(event) => setSnippet(event.target.value)} placeholder="Paste only the relevant code…" className="code-input" /></label>
          <Button type="submit" loading={sending} loadingText="Sharing…" className="primary-wide">Share with team</Button>
        </form>
        <p className="helper-callout">Issues and code snippets are stored by the backend. Connected teammates see issue updates and discussion without refreshing.</p>
      </Panel>
      <Panel title="Shared issues" description={`${issues.length} issue${issues.length === 1 ? "" : "s"} in the team workspace`} action={<Button size="sm" variant="outline" onClick={() => void refresh()}>↻ Refresh</Button>}>
        <label className="debug-author">Your display name<Input value={commentAuthor} maxLength={100} onChange={(event) => setCommentAuthor(event.target.value)} placeholder="Team member" /></label>
        {loading ? <LoadingState label="Loading team issues…" /> : issues.length ? <div className="issue-list">{issues.map((issue) => <article className="issue-card" key={issue.id}>
          <div className="issue-heading"><div><StatusTag status={issue.status} /><h3>{issue.title}</h3><small>{issue.id} · {new Date(issue.created_at).toLocaleString()}</small></div><Button size="sm" variant="outline" onClick={() => void toggleStatus(issue)}>{["resolved", "closed"].includes(issue.status.toLowerCase()) ? "Reopen" : "Resolve"}</Button></div>
          <p className="issue-description">{issue.description}</p>{issue.file && <small className="muted-cell">{issue.file}{issue.line ? `:${issue.line}` : ""}</small>}{issue.traceback && <pre className="issue-code">{issue.traceback}</pre>}
          {(snippets[issue.id] ?? []).map((item) => <pre className="issue-code" key={item.id}><small>{item.filename} · {item.author}</small>{item.content}</pre>)}
          {(comments[issue.id] ?? []).length > 0 && <div className="issue-comments" aria-label="Issue discussion">{comments[issue.id].map((comment) => <div className="issue-comment" key={comment.id}><strong>{comment.author || "Team member"}</strong><p>{comment.body}</p><time>{new Date(comment.created_at).toLocaleString()}</time></div>)}</div>}
          <form className="issue-comment-form" onSubmit={(event) => void addComment(event, issue)}><Textarea rows={2} value={commentDrafts[issue.id] ?? ""} onChange={(event) => setCommentDrafts((current) => ({ ...current, [issue.id]: event.target.value }))} maxLength={10000} placeholder="Add context or a debugging update…" aria-label={`Comment on ${issue.title}`} required /><Button size="sm" type="submit" loading={commentBusy === issue.id} disabled={!commentDrafts[issue.id]?.trim() || Boolean(commentBusy)}>Comment</Button></form>
          <div className="issue-actions"><Button size="sm" variant="ghost" onClick={() => void explain(issue)}>✦ Explain with AI</Button></div>{explanations[issue.id] && <div className="assistant-response"><strong>AI explanation</strong><pre>{explanations[issue.id]}</pre></div>}
        </article>)}</div> : <EmptyState icon="◎" title="No shared issues yet" description="When someone shares an error, it will show up here for the team." />}
      </Panel>
    </div>
  </>;
}
