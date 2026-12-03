import { Button } from "@chakra-ui/react";
import {
  Activity,
  FlaskConical,
  LayoutGrid,
  SlidersHorizontal,
  Sparkles,
  UsersRound,
  Workflow,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type PageKey = "overview" | "editor" | "experiments" | "metrics" | "debugging" | "testing";

const navigation: { key: PageKey; label: string; icon: LucideIcon; group: string }[] = [
  { key: "overview", label: "Overview", icon: LayoutGrid, group: "WORKSPACE" },
  { key: "editor", label: "AI Assistant", icon: Sparkles, group: "WORKSPACE" },
  { key: "experiments", label: "Hyperparameter Tuning", icon: SlidersHorizontal, group: "MODEL LAB" },
  { key: "testing", label: "Model Testing", icon: FlaskConical, group: "MODEL LAB" },
  { key: "debugging", label: "Collaborative Debugging", icon: UsersRound, group: "TEAM" },
  { key: "metrics", label: "Performance Insights", icon: Activity, group: "TEAM" },
];

interface Props {
  currentPage: PageKey;
  onNavigate: (page: PageKey) => void;
  apiOnline: boolean;
}

export function Sidebar({ currentPage, onNavigate, apiOnline }: Props) {
  const groups = [...new Set(navigation.map((item) => item.group))];

  return (
    <aside className="sidebar">
      <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); onNavigate("overview"); }}>
        <span className="brand-icon"><Workflow size={20} aria-hidden="true" /></span>
        <span>hyperflow</span><span className="brand-beta">BETA</span>
      </a>
      <div className="workspace-switcher">
        <span className="workspace-avatar">HF</span>
        <span><strong>HyperFlow Group 1</strong><small>Team workspace</small></span>
        <span className="chevron" aria-hidden="true">⌄</span>
      </div>
      <nav aria-label="Main navigation">
        {groups.map((group) => (
          <div className="nav-group" key={group}>
            <p>{group}</p>
            {navigation.filter((item) => item.group === group).map(({ key, label, icon: Icon }) => (
              <Button
                key={key}
                variant="ghost"
                className={`nav-link ${currentPage === key ? "selected" : ""}`}
                onClick={() => onNavigate(key)}
                aria-current={currentPage === key ? "page" : undefined}
              >
                <Icon className="nav-icon" size={17} aria-hidden="true" />
                <span>{label}</span>
              </Button>
            ))}
          </div>
        ))}
      </nav>
      <div className="sidebar-spacer" />
      <div className={`api-status ${apiOnline ? "online" : "offline"}`} role="status">
        <span className="status-dot" /><span>{apiOnline ? "Backend connected" : "Backend not connected"}</span>
      </div>
      <div className="profile">
        <span className="profile-avatar">MB</span>
        <span><strong>Mikayla Brown</strong><small>Project member</small></span>
        <Button variant="ghost" size="sm" aria-label="Open profile menu">···</Button>
      </div>
    </aside>
  );
}
