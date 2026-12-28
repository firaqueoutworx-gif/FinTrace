import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, fmtPct } from '../api/client';

export default function AgentComparisonPage() {
  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments });
  const [selectedExp, setSelectedExp] = useState<string>('');
  const activeId = selectedExp || experiments.find((e: any) => e.aggregate_metrics)?.id || experiments[0]?.id || '';

  const { data: metrics } = useQuery({
    queryKey: ['exp-metrics', activeId],
    queryFn: () => api.getExperimentMetrics(activeId),
    enabled: !!activeId,
  });

  const byAgent = metrics?.by_agent || {};
  const chartData = Object.entries(byAgent).map(([agent, m]: [string, any]) => ({
    agent,
    exact_success: Math.round((m.exact_task_success?.mean ?? 0) * 1000) / 10,
    numeric_accuracy: Math.round((m.numeric_accuracy?.mean ?? 0) * 1000) / 10,
    citation_recall: Math.round((m.citation_recall?.mean ?? 0) * 1000) / 10,
    abstention_accuracy: Math.round((m.abstention_accuracy?.mean ?? 0) * 1000) / 10,
    latency_ms: Math.round(m.latency_ms?.mean ?? 0),
    tool_calls: Number((m.tool_call_count?.mean ?? 0).toFixed(2)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Agent Comparison</h1>
          <p className="text-sm text-slate-600 mt-1">Observed benchmark metrics comparing Agent A, Agent B, and Agent C.</p>
        </div>
        <select
          value={activeId}
          onChange={(e) => setSelectedExp(e.target.value)}
          className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white"
        >
          {experiments.map((e: any) => (
            <option key={e.id} value={e.id}>{e.name} ({e.status})</option>
          ))}
        </select>
      </div>

      {chartData.length === 0 ? (
        <div className="card p-12 text-center text-sm text-slate-500">
          No evaluated experiment results available yet. Run an experiment to generate real comparison charts.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="card p-5">
              <h2 className="text-sm font-semibold text-slate-800 mb-4">Quality Metrics (%)</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="agent" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="exact_success" name="Exact Success" fill="#0b1220" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="numeric_accuracy" name="Numeric Acc." fill="#0d9488" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="citation_recall" name="Citation Recall" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="abstention_accuracy" name="Abstention Acc." fill="#6366f1" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5">
              <h2 className="text-sm font-semibold text-slate-800 mb-4">Average Latency (ms)</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="agent" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="latency_ms" name="Avg Latency (ms)" fill="#0f172a" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                <tr>
                  <th className="py-3 px-4">Agent</th>
                  <th className="py-3 px-4">Runs</th>
                  <th className="py-3 px-4">Exact Success</th>
                  <th className="py-3 px-4">Numeric Acc.</th>
                  <th className="py-3 px-4">Citation Prec.</th>
                  <th className="py-3 px-4">Citation Recall</th>
                  <th className="py-3 px-4">Unsupp. Claims</th>
                  <th className="py-3 px-4">Contradiction Recall</th>
                  <th className="py-3 px-4">Abstention Acc.</th>
                  <th className="py-3 px-4">Avg Tools</th>
                  <th className="py-3 px-4">Avg Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {Object.entries(byAgent).map(([agent, m]: [string, any]) => (
                  <tr key={agent}>
                    <td className="py-3 px-4 font-mono text-xs font-semibold text-navy-900">{agent}</td>
                    <td className="py-3 px-4 text-xs">{m.completed_runs}/{m.total_runs}</td>
                    <td className="py-3 px-4">{fmtPct(m.exact_task_success?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.numeric_accuracy?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.citation_precision?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.citation_recall?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.unsupported_claim_rate?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.contradiction_recall?.mean)}</td>
                    <td className="py-3 px-4">{fmtPct(m.abstention_accuracy?.mean)}</td>
                    <td className="py-3 px-4">{m.tool_call_count?.mean?.toFixed(2) ?? '0'}</td>
                    <td className="py-3 px-4">{m.latency_ms?.mean != null ? `${Math.round(m.latency_ms.mean)} ms` : 'N/A'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-500">{metrics?.statistical_note}</p>
        </>
      )}
    </div>
  );
}
