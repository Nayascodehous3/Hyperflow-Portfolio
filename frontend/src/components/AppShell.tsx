import { Button } from "@chakra-ui/react";
import type { ReactNode } from "react";

export type PageKey = "overview" | "editor" | "experiments" | "metrics" | "debugging" | "testing";

const navigation: { key: PageKey; label: string; icon: string; group: string }[] = [
  { key: "overview", label: "Overview", icon: "⌂", group: "WORKSPACE" },
  { key: "editor", label: "AI Assistant", icon: "‹›", group: "WORKSPACE" },
  { key: "experiments", label: "Hyperparameter Tuning", icon: "◈", group: "MODEL LAB" },
  { key: "testing", label: "Model Testing", icon: "✓", group: "MODEL LAB" },
  { key: "debugging", label: "Collaborative Debugging", icon: "◎", group: "TEAM" },
  { key: "metrics", label: "Performance Insights", icon: "⌁", group: "TEAM" },
];

interface Props {
  currentPage: PageKey;
  onNavigate: (page: PageKey) => void;
  apiOnline: boolean;
  children: ReactNode;
}

export default function AppShell({ currentPage, onNavigate, apiOnline, children }: Props) {
  const groups = [...new Set(navigation.map((item) => item.group))];
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); onNavigate("overview"); }}>
          <span className="brand-icon">H</span><span>hyperflow</span><span className="brand-beta">BETA</span>
        </a>
        <div className="workspace-switcher"><span className="workspace-avatar">HF</span><span><strong>HyperFlow Group 1</strong><small>Team workspace</small></span><span className="chevron">⌄</span></div>
        <nav aria-label="Main navigation">
          {groups.map((group) => (
            <div className="nav-group" key={group}>
              <p>{group}</p>
              {navigation.filter((item) => item.group === group).map((item) => (
                <Button
                  key={item.key}
                  variant="ghost"
                  className={`nav-link ${currentPage === item.key ? "selected" : ""}`}
                  onClick={() => onNavigate(item.key)}
                  aria-current={currentPage === item.key ? "page" : undefined}
                >
                  <span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span>
                </Button>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className={`api-status ${apiOnline ? "online" : "offline"}`}><span className="status-dot" /><span>{apiOnline ? "Backend connected" : "Backend not connected"}</span></div>
        <div className="profile"><span className="profile-avatar">MB</span><span><strong>Mikayla Brown</strong><small>Project member</small></span><Button variant="ghost" size="sm" aria-label="Open profile menu">···</Button></div>
      </aside>
      <div className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><span>HyperFlow</span><b>/</b><strong>{navigation.find((item) => item.key === currentPage)?.label}</strong></div>
          <div className="topbar-right"><span className="workspace-pill">Team workspace</span><span className="topbar-avatar">MB</span></div>
        </header>
        <main className="page-content">{children}</main>
      </div>
    </div>
  );
}
