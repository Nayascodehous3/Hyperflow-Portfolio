import { useEffect, useRef } from "react";
import { basicSetup } from "codemirror";
import { python } from "@codemirror/lang-python";
import { oneDark } from "@codemirror/theme-one-dark";
import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { yCollab } from "y-codemirror.next";
import type * as Y from "yjs";
import type { Awareness } from "y-protocols/awareness";

interface Props {
  document: Y.Doc;
  awareness: Awareness;
  onChange: (code: string) => void;
}

export default function LiveEditor({ document, awareness, onChange }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    const text = document.getText("python");
    const view = new EditorView({
      state: EditorState.create({
        doc: text.toString(),
        extensions: [
          basicSetup,
          python(),
          oneDark,
          yCollab(text, awareness),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) onChangeRef.current(update.state.doc.toString());
          }),
          EditorView.theme({
            "&": { height: "100%", fontSize: "14px" },
            ".cm-scroller": { overflow: "auto", fontFamily: "var(--font-mono, ui-monospace, monospace)" },
            ".cm-content": { minHeight: "420px", padding: "16px 0" },
            ".cm-gutters": { border: "none" },
          }),
        ],
      }),
      parent: host.current ?? undefined,
    });
    onChangeRef.current(text.toString());
    return () => view.destroy();
  }, [document, awareness]);

  return <div className="live-code-editor" ref={host} aria-label="Collaborative Python code editor" />;
}
