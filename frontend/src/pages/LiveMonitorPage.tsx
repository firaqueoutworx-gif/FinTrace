import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Activity, Square } from 'lucide-react';
import { api } from '../api/client';

export default function LiveMonitorPage() {
  const [params, setParams] = useSearchParams();
  const expId = params.get('experiment') || '';
  const [events, setEvents] = useState<any[]>([]);
  const [streamStatus, setStreamStatus] = useState<string>('idle');

  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments, refetchInterval: 3000 });
  const activeExpId = expId || experiments[0]?.id || '';
  const { data: exp } = useQuery({
    queryKey: ['experiment', activeExpId],
    queryFn: () => api.getExperiment(activeExpId),
    enabled: !!activeExpId,
    refetchInterval: 2000,
  });

  const cancelMut = useMutation({
    mutationFn: () => api.cancelExperiment(activeExpId),
  });

  useEffect(() => {
    if (!activeExpId) return;
    setEvents([]);
    setStreamStatus('connected');
    const es = new EventSource(`/api/v1/experiments/${activeExpId}/events`);
    es.onmessage = (e) => {
      try {
        const parsed = JSON.parse(e.data);
        setEvents((prev) => (prev.some((x) => x.id === parsed.id) ? prev : [...prev, parsed]));
      } catch {
        // ignore
      }
    };
    es.addEventListener('done', () => {
      setStreamStatus('completed');
      es.close();
    });
    es.onerror = () => {
      setStreamStatus('disconnected');
      es.close();
    };
    return () => es.close();
  }, [activeExpId]);

  const pct = exp?.total_runs ? Math.round(((exp.completed_runs + exp.failed_runs) / exp.total_runs) * 100) : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Live Execution Monitor</h1>
          <p className="text-sm text-slate-600 mt-1">Real-time execution events streamed via Server-Sent Events (SSE).</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={activeExpId}
            onChange={(e) => setParams({ experiment: e.target.value })}
            className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white"
          >
            {experiments.map((e: any) => (
              <option key={e.id} value={e.id}>{e.name} ({e.status})</option>
            ))}
          </select>
          {exp?.status === 'running' && (
            <button
              onClick={() => cancelMut.mutate()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-medium hover:bg-red-700"
            >
              <Square className="w-3.5 h-3.5" /> Cancel
            </button>
          )}
        </div>
      </div>

      {exp ? (
        <>
          <div className="card p-5 space-y-3">
            <div className="flex items-center justify-between text-sm">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-teal-600" />
                <span className="font-semibold text-slate-900">{exp.name}</span>
                <span className="badge bg-slate-100 text-slate-700">{exp.status}</span>
              </div>
              <span className="text-xs text-slate-500">SSE: {streamStatus}</span>
            </div>
            <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
              <div className="h-full bg-teal-600 transition-all" style={{ width: `${pct}%` }} />
            </div>
            <div className="flex gap-6 text-xs text-slate-600">
              <span>Completed: <strong>{exp.completed_runs}</strong></span>
              <span>Failed: <strong>{exp.failed_runs}</strong></span>
              <span>Total: <strong>{exp.total_runs}</strong></span>
              <span>Progress: <strong>{pct}%</strong></span>
            </div>
          </div>

          <div className="card p-4">
            <h2 className="text-sm font-semibold text-slate-800 mb-3">Execution Event Log ({events.length})</h2>
            <div className="max-h-[480px] overflow-y-auto space-y-2 font-mono text-xs">
              {events.length === 0 ? (
                <div className="text-slate-400 py-6 text-center">No events recorded yet for this experiment.</div>
              ) : (
                events.map((ev) => (
                  <div key={ev.id} className="flex items-start gap-3 py-1.5 px-2.5 rounded bg-slate-50 border border-slate-100">
                    <span className="text-slate-400 shrink-0">{ev.created_at?.slice(11, 19)}</span>
                    <span className="badge bg-teal-50 text-teal-800 shrink-0">{ev.event_type}</span>
                    <span className="text-slate-700">{ev.message}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      ) : (
        <div className="card p-10 text-center text-sm text-slate-500">No experiments found. Launch an experiment first.</div>
      )}
    </div>
  );
}
