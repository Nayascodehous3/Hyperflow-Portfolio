import { Workflow } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { features, overview } from './navigation'

export function Sidebar() {
  return (
    <aside className="sidebar">
      <NavLink className="brand" to="/" end>
        <span className="brand-icon"><Workflow size={22} aria-hidden="true" /></span>
        HyperFlow
      </NavLink>
      <nav className="navigation" aria-label="Dashboard">
        {[overview, ...Object.values(features)].map(({ path, label, icon: Icon }) => (
          <NavLink className="nav-link" key={path} to={path} end>
            <Icon size={18} aria-hidden="true" />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
