import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Bot, CheckCircle2, AlertCircle } from 'lucide-react';
import { api } from '../api/client';

export default function AgentArchitecturePage() {
  const { data: agents = [] } = useQuery({ queryKey: ['agents'], queryFn: api.listAgents });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Agent Architectures</h1>
        <p className="text-sm text-slate-600 mt-1">
          Three benchmark architectures evaluated on the identical document corpus, task set, local Ollama model, and retrieval configuration.
        </p>
      </div>

      <div className="space-y-5">
        {agents.map((a: any) => (
          <div key={a.id} className="card p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-navy-900 text-teal-400 flex items-center justify-center">
                  <Bot className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">{a.name}</h2>
                  <p className="text-sm text-slate-600">{a.description}</p>
                </div>
              </div>
              <span className="badge bg-slate-100 text-slate-700 font-mono">{a.id} · v{a.version}</span>
            </div>

            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">Execution Workflow</div>
              <div className="flex flex-wrap items-center gap-2">
                {a.workflow.map((step: string, idx: number) => (
                  <div key={step} className="flex items-center gap-2">
                    <span className="px-3 py-1.5 rounded-lg bg-teal-50 border border-teal-200 text-xs font-medium text-teal-900">
                      {step}
                    </span>
                    {idx < a.workflow.length - 1 && <ArrowRight className="w-4 h-4 text-slate-400" />}
                  </div>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-100">
              <div>
                <div className="text-xs font-semibold text-slate-700 mb-2">Capabilities</div>
                <ul className="space-y-1.5">
                  {a.capabilities.map((c: string) => (
                    <li key={c} className="flex items-center gap-2 text-xs text-slate-600">
                      <CheckCircle2 className="w-3.5 h-3.5 text-teal-600 shrink-0" /> {c}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className="text-xs font-semibold text-slate-700 mb-2">Known Limitations</div>
                <ul className="space-y-1.5">
                  {a.limitations.map((l: string) => (
                    <li key={l} className="flex items-center gap-2 text-xs text-slate-600">
                      <AlertCircle className="w-3.5 h-3.5 text-amber-500 shrink-0" /> {l}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
