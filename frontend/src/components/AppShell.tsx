import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import { Sidebar, type PageKey } from "./Sidebar";
export type { PageKey } from "./Sidebar";

const pageLabels: Record<PageKey, string> = {
  overview: "Overview",
  editor: "AI Assistant",
  experiments: "Hyperparameter Tuning",
  testing: "Model Testing",
  debugging: "Collaborative Debugging",
  metrics: "Performance Insights",
};

interface Props {
  currentPage: PageKey;
  onNavigate: (page: PageKey) => void;
  apiOnline: boolean;
  children: ReactNode;
}

export default function AppShell({ currentPage, onNavigate, apiOnline, children }: Props) {
  const main = useRef<HTMLElement>(null);
  const previousPage = useRef(currentPage);

  useEffect(() => {
    const heading = main.current?.querySelector("h1");
    document.title = `${pageLabels[currentPage]} · HyperFlow`;
    if (previousPage.current !== currentPage) {
      heading?.focus();
      previousPage.current = currentPage;
    }
  }, [currentPage]);

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Sidebar currentPage={currentPage} onNavigate={onNavigate} apiOnline={apiOnline} />
      <div className="main-area">
        <header className="topbar">
          <div className="breadcrumb" aria-label="Breadcrumb">
            <span>HyperFlow</span><b aria-hidden="true">/</b><strong>{pageLabels[currentPage]}</strong>
          </div>
          <div className="topbar-right">
            <span className="workspace-pill">Team workspace</span>
            <span className="topbar-avatar" aria-label="Mikayla Brown">MB</span>
          </div>
        </header>
        <main className="page-content" id="main-content" ref={main} tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
