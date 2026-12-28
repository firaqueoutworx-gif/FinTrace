import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileText } from 'lucide-react';
import { api } from '../api/client';

export default function ReportsPage() {
  const qc = useQueryClient();
  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments });
  const { data: reports = [] } = useQuery({ queryKey: ['reports'], queryFn: api.listReports });
  const [expId, setExpId] = useState('');
  const [fmt, setFmt] = useState<'markdown' | 'json' | 'csv' | 'pdf'>('markdown');
  const [preview, setPreview] = useState<string>('');

  const genMut = useMutation({
    mutationFn: () => api.generateReport({ experiment_id: expId || undefined, format: fmt }),
    onSuccess: (r) => {
      setPreview(r.content_markdown || '');
      qc.invalidateQueries({ queryKey: ['reports'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Research Reports</h1>
        <p className="text-sm text-slate-600 mt-1">Generate and export research reports strictly from persisted experimental results.</p>
      </div>

      <div className="card p-5 flex flex-wrap items-end gap-4">
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs font-semibold text-slate-700 mb-1">Experiment</label>
          <select value={expId} onChange={(e) => setExpId(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
            <option value="">Latest experiment (if any)</option>
            {experiments.map((e: any) => (
              <option key={e.id} value={e.id}>{e.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Export Format</label>
          <select value={fmt} onChange={(e) => setFmt(e.target.value as any)} className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
            <option value="markdown">Markdown (.md)</option>
            <option value="json">JSON (.json)</option>
            <option value="csv">CSV (.csv)</option>
            <option value="pdf">PDF (.pdf)</option>
          </select>
        </div>
        <button
          onClick={() => genMut.mutate()}
          disabled={genMut.isPending}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800"
        >
          <FileText className="w-4 h-4" />
          {genMut.isPending ? 'Generating...' : 'Generate Report'}
        </button>
      </div>

      {preview && (
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Latest Generated Preview</h2>
          <pre className="whitespace-pre-wrap text-xs bg-slate-50 border border-slate-200 rounded-lg p-4 font-mono max-h-96 overflow-y-auto">
            {preview}
          </pre>
        </div>
      )}

      <div className="card p-5 space-y-2">
        <h2 className="text-sm font-semibold text-slate-800">Saved Reports ({reports.length})</h2>
        {reports.length === 0 ? (
          <p className="text-xs text-slate-400">No reports generated yet.</p>
        ) : (
          reports.map((r: any) => (
            <div key={r.id} className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0 text-sm">
              <div>
                <div className="font-medium text-slate-800">{r.title}</div>
                <div className="text-xs text-slate-500">{r.format} · {r.created_at?.slice(0, 19)}</div>
              </div>
              <a
                href={`/api/v1/reports/${r.id}/export`}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-teal-700 hover:underline"
              >
                <Download className="w-3.5 h-3.5" /> Download
              </a>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
