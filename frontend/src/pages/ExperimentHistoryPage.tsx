import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, fmtPct } from '../api/client';

export default function ExperimentHistoryPage() {
  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Experiment History</h1>
        <p className="text-sm text-slate-600 mt-1">Reproducible audit trail of all benchmark runs, configurations, hashes, and statuses.</p>
      </div>

      <div className="card overflow-hidden">
        {experiments.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">No experiments recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                <tr>
                  <th className="py-3 px-4">Experiment</th>
                  <th className="py-3 px-4">Model</th>
                  <th className="py-3 px-4">Retrieval</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Runs</th>
                  <th className="py-3 px-4">Best Exact Success</th>
                  <th className="py-3 px-4">Runtime</th>
                  <th className="py-3 px-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {experiments.map((e: any) => {
                  const byAgent = e.aggregate_metrics?.by_agent || {};
                  const best = Math.max(0, ...Object.values(byAgent).map((m: any) => m.exact_task_success?.mean ?? 0));
                  return (
                    <tr key={e.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4">
                        <div className="font-medium text-slate-900">{e.name}</div>
                        <div className="text-xs font-mono text-slate-400">{e.id}</div>
                      </td>
                      <td className="py-3 px-4 font-mono text-xs">{e.model_name}</td>
                      <td className="py-3 px-4 text-xs">{e.retrieval_strategy} (k={e.top_k})</td>
                      <td className="py-3 px-4"><span className="badge bg-slate-100 text-slate-700">{e.status}</span></td>
                      <td className="py-3 px-4 text-xs">{e.completed_runs}/{e.total_runs}</td>
                      <td className="py-3 px-4 text-xs">{Object.keys(byAgent).length ? fmtPct(best) : 'N/A'}</td>
                      <td className="py-3 px-4 text-xs">{e.runtime_ms != null ? `${(e.runtime_ms / 1000).toFixed(1)}s` : '—'}</td>
                      <td className="py-3 px-4 text-xs space-x-2">
                        <Link to={`/monitor?experiment=${e.id}`} className="text-teal-700 hover:underline">Monitor</Link>
                        <Link to="/compare" className="text-navy-900 hover:underline">Compare</Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
