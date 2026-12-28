import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bot,
  Database,
  FileSearch,
  FileText,
  History,
  LayoutDashboard,
  ListChecks,
  Play,
  Settings,
  ShieldCheck,
} from 'lucide-react';

const NAV = [
  { to: '/', label: 'Research Overview', icon: LayoutDashboard },
  { to: '/dataset', label: 'Dataset Explorer', icon: Database },
  { to: '/tasks', label: 'Benchmark Tasks', icon: ListChecks },
  { to: '/agents', label: 'Agent Architectures', icon: Bot },
  { to: '/experiments/new', label: 'Experiment Launcher', icon: Play },
  { to: '/monitor', label: 'Live Monitor', icon: Activity },
  { to: '/compare', label: 'Agent Comparison', icon: BarChart3 },
  { to: '/evidence', label: 'Evidence Inspector', icon: FileSearch },
  { to: '/history', label: 'Experiment History', icon: History },
  { to: '/reports', label: 'Research Reports', icon: FileText },
  { to: '/settings', label: 'System Settings', icon: Settings },
];

export default function AppLayout() {
  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 shrink-0 bg-navy-900 text-slate-200 flex flex-col border-r border-navy-700">
        <div className="px-5 py-5 border-b border-navy-700">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-teal-500/15 border border-teal-400/30 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-teal-400" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">FinTrace-Bench</div>
              <div className="text-[11px] text-slate-400">Research Platform v0.1</div>
            </div>
          </div>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                  isActive
                    ? 'bg-teal-500/15 text-teal-300 font-medium border border-teal-500/30'
                    : 'text-slate-300 hover:bg-navy-800 hover:text-white border border-transparent'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="px-4 py-3 border-t border-navy-700 text-[11px] text-slate-400">
          <div>Zero-cost local execution</div>
          <div className="text-teal-400/90 mt-0.5">Ground truth isolated</div>
        </div>
      </aside>
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-7">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
