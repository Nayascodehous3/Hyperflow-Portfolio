import { useEffect, useRef } from "react";
import { basicSetup } from "codemirror";
import { python } from "@codemirror/lang-python";
import { oneDark } from "@codemirror/theme-one-dark";
import { EditorState, Prec, StateEffect, StateField } from "@codemirror/state";
import type { Extension } from "@codemirror/state";
import { Decoration, EditorView, WidgetType, keymap } from "@codemirror/view";
import { yCollab } from "y-codemirror.next";
import type * as Y from "yjs";
import type { Awareness } from "y-protocols/awareness";
import { getCodeCompletion, type AIProvider } from "../../api";

class GhostText extends WidgetType {
  constructor(readonly text: string) { super(); }
  toDOM() {
    const span = document.createElement("span");
    span.className = "cm-inline-ai-ghost";
    span.textContent = this.text;
    span.setAttribute("aria-hidden", "true");
    return span;
  }
  eq(other: GhostText) { return other.text === this.text; }
}

const setGhost = StateEffect.define<string | null>();
const ghostField = StateField.define<{ decorations: ReturnType<typeof Decoration.set>; text: string }>({
  create: () => ({ decorations: Decoration.none, text: "" }),
  update(value, transaction) {
    let next = { decorations: value.decorations.map(transaction.changes), text: value.text };
    for (const effect of transaction.effects) {
      if (!effect.is(setGhost)) continue;
      next = effect.value ? {
        text: effect.value,
        decorations: Decoration.set([Decoration.widget({ widget: new GhostText(effect.value), side: 1 }).range(transaction.newSelection.main.head)]),
      } : { decorations: Decoration.none, text: "" };
    }
    if (transaction.docChanged || transaction.selection) {
      const cursor = transaction.newSelection.main;
      if (!cursor.empty || (value.text && cursor.head !== transaction.startState.selection.main.head)) next = { decorations: Decoration.none, text: "" };
    }
    return next;
  },
  provide: (field) => EditorView.decorations.from(field, (value) => value.decorations),
});

interface Props {
  code: string;
  onChange: (code: string) => void;
  provider: AIProvider;
  modelFamily: string;
  framework: string;
  taskType: string;
  enabled?: boolean;
  onAvailability?: (available: boolean, message?: string) => void;
  document?: Y.Doc;
  awareness?: Awareness;
}

export default function SmartCodeEditor({ code, onChange, provider, modelFamily, framework, taskType, enabled = true, onAvailability, document, awareness }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const callbackRef = useRef({ onChange, provider, modelFamily, framework, taskType, enabled, onAvailability });
  callbackRef.current = { onChange, provider, modelFamily, framework, taskType, enabled, onAvailability };
  const completionTimer = useRef<number | undefined>(undefined);
  const completionRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const ytext = document?.getText("python");
    const extras: Extension[] = [];
    if (ytext && awareness) extras.push(yCollab(ytext, awareness));
    const initial = ytext?.toString() ?? code;
    const view = new EditorView({
      state: EditorState.create({
        doc: initial,
        extensions: [
          basicSetup, python(), oneDark, ghostField, ...extras,
          Prec.highest(keymap.of([{ key: "Tab", run(current) {
            const text = current.state.field(ghostField).text;
            if (!text) return false;
            const cursor = current.state.selection.main.head;
            current.dispatch({ changes: { from: cursor, insert: text }, selection: { anchor: cursor + text.length } });
            return true;
          } }])),
          EditorView.domEventHandlers({ keydown(event, current) {
            if (event.key !== "Escape" || !current.state.field(ghostField).text) return false;
            current.dispatch({ effects: setGhost.of(null) });
            return true;
          } }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) callbackRef.current.onChange(update.state.doc.toString());
            const typed = update.transactions.some((transaction) => transaction.isUserEvent("input.type") || transaction.isUserEvent("input.paste"));
            if (!typed || !callbackRef.current.enabled) return;
            if (completionTimer.current) window.clearTimeout(completionTimer.current);
            completionRequest.current?.abort();
            queueMicrotask(() => {
              if (viewRef.current === update.view) update.view.dispatch({ effects: setGhost.of(null) });
            });
            const source = update.state.doc.toString();
            const cursor = update.state.selection.main;
            if (!cursor.empty || !source.trim()) return;
            completionTimer.current = window.setTimeout(() => {
              const controller = new AbortController();
              completionRequest.current = controller;
              const currentProvider = callbackRef.current.provider;
              const currentFamily = callbackRef.current.modelFamily;
              const currentFramework = callbackRef.current.framework;
              const currentTask = callbackRef.current.taskType;
              void getCodeCompletion({ code: source, cursorOffset: cursor.head, modelFamily: currentFamily, framework: currentFramework, taskType: currentTask, provider: currentProvider }, controller.signal)
                .then((result) => {
                  if (controller.signal.aborted) return;
                  callbackRef.current.onAvailability?.(result.available, result.message ?? undefined);
                  const current = viewRef.current;
                  if (!result.available || !result.completion || !current || current.state.doc.toString() !== source || current.state.selection.main.head !== cursor.head || !current.hasFocus) return;
                  current.dispatch({ effects: setGhost.of(result.completion) });
                })
                .catch((error: unknown) => {
                  if (!controller.signal.aborted) callbackRef.current.onAvailability?.(false, error instanceof Error ? error.message : "Inline completion unavailable.");
                });
            }, 850);
          }),
          EditorView.theme({
            "&": { height: "100%", minHeight: "385px", fontSize: "13px" },
            ".cm-scroller": { overflow: "auto", fontFamily: "var(--font-mono, ui-monospace, monospace)" },
            ".cm-content": { minHeight: "385px", padding: "12px 0" },
            ".cm-gutters": { border: "none" },
          }),
        ],
      }),
      parent: host.current ?? undefined,
    });
    viewRef.current = view;
    callbackRef.current.onChange(initial);
    return () => {
      if (completionTimer.current) window.clearTimeout(completionTimer.current);
      completionRequest.current?.abort();
      viewRef.current = null;
      view.destroy();
    };
  }, [document, awareness]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view || document) return;
    const current = view.state.doc.toString();
    if (current !== code) view.dispatch({ changes: { from: 0, to: current.length, insert: code } });
  }, [code, document]);

  return <div className="smart-code-editor" ref={host} aria-label="Python editor with AI inline completions" />;
}
