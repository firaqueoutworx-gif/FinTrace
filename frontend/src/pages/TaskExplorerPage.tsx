import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Lock, Eye, EyeOff } from 'lucide-react';
import { api } from '../api/client';

export default function TaskExplorerPage() {
  const [split, setSplit] = useState('all');
  const [category, setCategory] = useState('');
  const [selectedTask, setSelectedTask] = useState<string | null>(null);
  const [showEvalGT, setShowEvalGT] = useState(false);

  const { data: tasks = [] } = useQuery({
    queryKey: ['tasks', 'pilot_v1', split, category],
    queryFn: () => api.listTasks('pilot_v1', { split, category: category || undefined }),
  });

  const { data: gt } = useQuery({
    queryKey: ['gt', 'pilot_v1', selectedTask],
    queryFn: () => api.getEvaluatorGroundTruth('pilot_v1', selectedTask!),
    enabled: !!selectedTask && showEvalGT,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Benchmark Task Explorer</h1>
          <p className="text-sm text-slate-600 mt-1">
            Browse the 15 pilot tasks. Ground-truth labels are strictly isolated behind a separate evaluator-only view.
          </p>
        </div>
        <div className="flex gap-2">
          <select value={split} onChange={(e) => setSplit(e.target.value)} className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white">
            <option value="all">All splits</option>
            <option value="dev">dev (C1–C3)</option>
            <option value="held_out">held_out (C4–C5)</option>
          </select>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white">
            <option value="">All categories</option>
            <option value="reconciliation">reconciliation</option>
            <option value="profit">profit</option>
            <option value="risk">risk</option>
          </select>
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
              <tr>
                <th className="py-3 px-4">Task ID</th>
                <th className="py-3 px-4">Company</th>
                <th className="py-3 px-4">Split</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Difficulty</th>
                <th className="py-3 px-4">Question</th>
                <th className="py-3 px-4">Inspector</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tasks.map((t: any) => (
                <tr key={t.task_id} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-mono text-xs font-semibold text-navy-900">{t.task_id}</td>
                  <td className="py-3 px-4 font-mono text-xs">{t.company_id}</td>
                  <td className="py-3 px-4">
                    <span className={`badge ${t.split === 'held_out' ? 'bg-indigo-50 text-indigo-700' : 'bg-slate-100 text-slate-700'}`}>{t.split}</span>
                  </td>
                  <td className="py-3 px-4"><span className="badge bg-teal-50 text-teal-700">{t.category}</span></td>
                  <td className="py-3 px-4 text-xs text-slate-600">{t.difficulty}</td>
                  <td className="py-3 px-4 text-slate-800 max-w-md">{t.question}</td>
                  <td className="py-3 px-4">
                    <button
                      onClick={() => { setSelectedTask(t.task_id); setShowEvalGT(false); }}
                      className="text-xs font-medium text-teal-700 hover:underline"
                    >
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {selectedTask && (
        <div className="card p-5 space-y-4 border-l-4 border-l-navy-900">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Task {selectedTask} — Evaluator-Only Separation</h2>
            <button
              onClick={() => setShowEvalGT(!showEvalGT)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-300 text-xs font-medium text-amber-900 hover:bg-amber-100"
            >
              {showEvalGT ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showEvalGT ? 'Hide Evaluator Label' : 'Reveal Evaluator-Only Label'}
            </button>
          </div>
          {!showEvalGT ? (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Lock className="w-4 h-4" />
              Ground-truth labels are hidden and strictly excluded from agent execution and MCP tools.
            </div>
          ) : gt ? (
            <pre className="text-xs bg-slate-900 text-slate-100 rounded-lg p-4 overflow-x-auto">
              {JSON.stringify(gt, null, 2)}
            </pre>
          ) : (
            <div className="text-xs text-slate-500">Loading evaluator record...</div>
          )}
        </div>
      )}
    </div>
  );
}
