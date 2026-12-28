import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';

export default function SettingsPage() {
  const { data: status } = useQuery({ queryKey: ['system-status'], queryFn: api.getSystemStatus });

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">System Settings</h1>
        <p className="text-sm text-slate-600 mt-1">Read-only view of local runtime configuration, Ollama models, and storage paths (no secrets exposed).</p>
      </div>

      <div className="card p-6 space-y-3 text-sm">
        <Row label="Application Version" value={status?.app_version} />
        <Row label="Ollama Endpoint" value={status?.ollama_url} mono />
        <Row label="Ollama Connected" value={status?.ollama_connected ? 'Yes' : 'No'} />
        <Row label="Default LLM Model" value={status?.default_llm_model} mono />
        <Row label="Default Embedding Model" value={status?.default_embedding_model} mono />
        <Row label="Default Retrieval Strategy" value={status?.default_retrieval_strategy} mono />
        <Row label="Default Top-K" value={String(status?.default_top_k ?? '')} />
        <Row label="Dataset Path" value={status?.dataset_path} mono />
        <Row label="Dataset Exists" value={status?.dataset_exists ? 'Yes' : 'No'} />
        <Row label="SQLite Database" value={status?.database_path} mono />
        <Row label="Chroma Directory" value={status?.chroma_dir} mono />
      </div>

      <div className="card p-6 space-y-2">
        <h2 className="text-sm font-semibold text-slate-800">Installed Local Ollama Models</h2>
        {(status?.installed_models || []).length === 0 ? (
          <p className="text-xs text-slate-500">No models detected. Ensure Ollama is running and pull a model (e.g. <code>ollama pull llama3.1:8b</code>).</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {status.installed_models.map((m: string) => (
              <span key={m} className="badge bg-navy-900 text-teal-300 font-mono">{m}</span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value?: string; mono?: boolean }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 py-1.5 border-b border-slate-100 last:border-0">
      <span className="text-slate-600">{label}</span>
      <span className={`${mono ? 'font-mono text-xs' : 'font-medium'} text-slate-900 break-all`}>{value || '—'}</span>
    </div>
  );
}
